"""Cohere Transcribe cloud adapter for cohere-transcribe-2.0-nano (zero local storage)."""
import logging
import mimetypes
import os
import time
from pathlib import Path

import httpx

from app.ai.providers.base import AIProvider, ProviderNotConfigured
from app.ai.providers.whisper_hf import DIARIZE_PROMPT
from app.core.config import settings

COHERE_URL = "https://api.cohere.com/v2/audio/transcriptions"
AUDIO_EXTS = {".flac", ".mp3", ".mpeg", ".mpga", ".ogg", ".wav"}
log = logging.getLogger("cohere_transcribe")


class CohereTranscribeProvider(AIProvider):
    name = "cohere-transcribe"

    def __init__(self, llm: AIProvider, transport: httpx.BaseTransport | None = None):
        self.model = settings.cohere_transcribe_model
        self.llm = llm
        self.transport = transport

    def check_configured(self):
        if not settings.cohere_api_key:
            raise ProviderNotConfigured(
                "COHERE_API_KEY is not configured. Set your Cohere API key in backend/.env to use "
                f"{self.model} in the cloud."
            )
        self.llm.check_configured()

    def _infer(self, media_path: str, language_hint: str) -> dict:
        ctype = mimetypes.guess_type(media_path)[0] or "audio/mpeg"
        headers = {"Authorization": f"Bearer {settings.cohere_api_key}"}
        lang = "en" if "english" in language_hint.lower() and "auto" not in language_hint.lower() else "auto"
        data = {"model": self.model, "language": lang}

        with open(media_path, "rb") as f:
            files = {"file": (Path(media_path).name, f, ctype)}
            with httpx.Client(timeout=300, transport=self.transport) as client:
                for attempt in range(4):
                    f.seek(0)
                    resp = client.post(COHERE_URL, headers=headers, data=data, files=files)
                    if resp.status_code in (429, 500, 503) and attempt < 3:
                        time.sleep(5 * (attempt + 1))
                        continue
                    if resp.status_code >= 400:
                        raise RuntimeError(f"Cohere Transcribe error ({resp.status_code}): {resp.text[:300]}")
                    return resp.json()
        raise RuntimeError("Cohere Transcribe request timed out after retries")

    def transcribe(self, media_path: str, language_hint: str, part: int = 1, known_roles: str = "") -> dict:
        self.check_configured()
        ext = Path(media_path).suffix.lower()
        size_mb = os.path.getsize(media_path) / (1024 * 1024)
        # Cohere accepts audio-only <= 25 MB and does not support Malayalam
        if ext not in AUDIO_EXTS or size_mb > 25 or "malayalam" in language_hint.lower() and "auto" not in language_hint.lower():
            log.info("Falling back to %s (ext=%s, size=%.1fMB, lang=%s)", self.llm.name, ext, size_mb, language_hint)
            return self.llm.transcribe(media_path, language_hint, part=part, known_roles=known_roles)

        raw = self._infer(media_path, language_hint)
        segs = []
        for s in raw.get("segments") or raw.get("words") or []:
            text = str(s.get("text") or s.get("word") or "").strip()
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
