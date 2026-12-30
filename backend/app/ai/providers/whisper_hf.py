"""Hugging Face Inference API adapter for openai/whisper-large-v3 (cloud, zero local storage)."""
import mimetypes
import time

import httpx

from app.ai.providers.base import AIProvider, ProviderNotConfigured
from app.core.config import settings

DIARIZE_PROMPT = """You are given a timestamped transcript of a recorded technical interview (mixed Malayalam and English, no speaker labels yet).
IMPORTANT: The speakers ONLY speak English and Malayalam (NEVER Tamil). If the speech-to-text output misheard Malayalam as Tamil script or Tamil words, interpret the intended Malayalam/English meaning in context.
1. Assign each segment to a speaker ("Speaker 1", "Speaker 2", ...) based on conversational turns (questions vs answers).
2. Convert/translate any Malayalam words or sentences into clear, natural English while keeping all English technical terms (Python, Django, ORM, MVT, API, React, SQL, etc.) exact. Keep start and end timestamps unchanged.
3. Also return "speaker_roles" guessing who is "reviewer" (asks technical questions) and "candidate" (answers),
with "confidence" (0-1) and "reason". If unsure, use "unknown" and low confidence.

SEGMENTS:
{segments}

Return JSON:
- "language": "english", "malayalam", or "mixed"
- "segments": list of {{"start": number, "end": number, "speaker": string, "text": string}}
- "speaker_roles": list of {{"label": string, "role": string, "confidence": number, "reason": string}}
"""


class WhisperHFProvider(AIProvider):
    name = "whisper-hf"

    def __init__(self, llm: AIProvider, transport: httpx.BaseTransport | None = None):
        self.model = settings.hf_whisper_model
        self.llm = llm
        self.transport = transport

    def check_configured(self):
        if not settings.hf_token:
            raise ProviderNotConfigured(
                "HF_TOKEN is not configured. Set your Hugging Face token in backend/.env to use "
                f"{self.model} without downloading it locally."
            )
        self.llm.check_configured()

    def _infer(self, media_path: str) -> dict:
        ctype = mimetypes.guess_type(media_path)[0] or "audio/mpeg"
        url = f"https://router.huggingface.co/hf-inference/models/{self.model}"
        headers = {"Authorization": f"Bearer {settings.hf_token}", "Content-Type": ctype}
        with open(media_path, "rb") as f:
            data = f.read()
        with httpx.Client(timeout=300, transport=self.transport) as client:
            for attempt in range(4):
                resp = client.post(url, headers=headers, content=data)
                if resp.status_code in (429, 503) and attempt < 3:
                    time.sleep(5 * (attempt + 1))
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"Hugging Face Whisper error ({resp.status_code}): {resp.text[:300]}")
                return resp.json()
        raise RuntimeError("Hugging Face Whisper request timed out after retries")

    def transcribe(self, media_path: str, language_hint: str, part: int = 1, known_roles: str = "") -> dict:
        self.check_configured()
        raw = self._infer(media_path)
        chunks = raw.get("chunks") or []
        segs = []
        for c in chunks:
            ts = c.get("timestamp") or [0.0, 0.0]
            start = float(ts[0] or 0.0)
            end = float(ts[1] if len(ts) > 1 and ts[1] is not None else start + 5.0)
            text = str(c.get("text", "")).strip()
            if text:
                segs.append({"start": start, "end": end, "text": text})
        if not segs and raw.get("text"):
            segs = [{"start": 0.0, "end": 10.0, "text": str(raw["text"]).strip()}]
        if not segs:
            return {"language": "unknown", "segments": [], "speaker_roles": []}

        seg_txt = "\n".join(f"[{s['start']:.1f}-{s['end']:.1f}] {s['text']}" for s in segs)
        return self.llm.generate_json(DIARIZE_PROMPT.format(segments=seg_txt))

    def generate_json(self, prompt: str, schema: dict | None = None) -> dict:
        return self.llm.generate_json(prompt, schema)
