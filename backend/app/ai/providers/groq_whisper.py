"""Groq cloud Whisper adapter for whisper-large-v3 (zero local storage)."""
import logging
import mimetypes
import os
import time
from pathlib import Path

import httpx

from app.ai.providers.base import AIProvider, ProviderNotConfigured
from app.ai.providers.whisper_hf import DIARIZE_PROMPT
from app.core.config import settings

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
log = logging.getLogger("groq_whisper")


class GroqWhisperProvider(AIProvider):
    name = "groq-whisper"

    def __init__(self, llm: AIProvider, transport: httpx.BaseTransport | None = None):
        self.model = settings.groq_whisper_model
        self.llm = llm
        self.transport = transport

    def check_configured(self):
        if not settings.groq_api_key:
            raise ProviderNotConfigured(
                "GROQ_API_KEY is not configured. Set your Groq API key in backend/.env to use "
                f"{self.model} in the cloud."
            )
        self.llm.check_configured()

    def _infer(self, media_path: str, language_hint: str) -> dict:
        ctype = mimetypes.guess_type(media_path)[0] or "audio/mpeg"
        headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
        data: dict[str, str] = {
            "model": self.model,
            "response_format": "verbose_json",
            "prompt": "Technical interview in English and Malayalam. Terms: Python, Django, ORM, MVT, React, Node.js, JavaScript, TypeScript, SQL, PostgreSQL, REST API, Docker, Git.",
        }
        hint = language_hint.lower()
        if "english" in hint and "auto" not in hint:
            data["language"] = "en"
        else:
            # Lock non-English detection to Malayalam so Whisper never misdetects it as Tamil
            data["language"] = "ml"

        with open(media_path, "rb") as f:
            files = {"file": (Path(media_path).name, f, ctype)}
            with httpx.Client(timeout=300, transport=self.transport) as client:
                for attempt in range(4):
                    f.seek(0)
                    resp = client.post(GROQ_URL, headers=headers, data=data, files=files)
                    if resp.status_code in (429, 500, 503) and attempt < 3:
                        time.sleep(5 * (attempt + 1))
                        continue
                    if resp.status_code >= 400:
                        raise RuntimeError(f"Groq Whisper error ({resp.status_code}): {resp.text[:300]}")
                    return resp.json()
        raise RuntimeError("Groq Whisper request timed out after retries")

    def transcribe(self, media_path: str, language_hint: str, part: int = 1, known_roles: str = "") -> dict:
        self.check_configured()
        size_mb = os.path.getsize(media_path) / (1024 * 1024)
        if size_mb > 25:
            log.info("File is %.1f MB (> 25 MB Groq limit); falling back to %s", size_mb, self.llm.name)
            return self.llm.transcribe(media_path, language_hint, part=part, known_roles=known_roles)
        raw = self._infer(media_path, language_hint)
        segs = []
        for s in raw.get("segments") or []:
            text = str(s.get("text", "")).strip()
            if text:
                segs.append({"start": float(s.get("start", 0.0)), "end": float(s.get("end", 0.0)), "text": text})
        if not segs and raw.get("text"):
            segs = [{"start": 0.0, "end": 10.0, "text": str(raw["text"]).strip()}]
        if not segs:
            return {"language": "unknown", "segments": [], "speaker_roles": []}

        seg_txt = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segs)
        return self.llm.generate_json(DIARIZE_PROMPT.format(segments=seg_txt))

    def generate_json(self, prompt: str, schema: dict | None = None) -> dict:
        return self.llm.generate_json(prompt, schema)
