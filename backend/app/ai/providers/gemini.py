import json
import time

from app.ai.prompts import CONTINUATION, TRANSCRIBE_PROMPT
from app.ai.providers.base import AIProvider, ProviderNotConfigured
from app.core.config import settings

_TRANSCRIBE_SCHEMA = {
    "type": "object",
    "properties": {
        "language": {"type": "string"},
        "segments": {"type": "array", "items": {"type": "object", "properties": {
            "start": {"type": "number"}, "end": {"type": "number"},
            "speaker": {"type": "string"}, "text": {"type": "string"}},
            "required": ["start", "end", "speaker", "text"]}},
        "speaker_roles": {"type": "array", "items": {"type": "object", "properties": {
            "label": {"type": "string"}, "role": {"type": "string"},
            "confidence": {"type": "number"}, "reason": {"type": "string"}},
            "required": ["label", "role", "confidence"]}},
    },
    "required": ["language", "segments", "speaker_roles"],
}


def _loads(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[4:] if text.lower().startswith("json") else text
    return json.loads(text)


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self):
        self.model = settings.gemini_model
        self._client = None

    def check_configured(self):
        if not settings.gemini_api_key:
            raise ProviderNotConfigured(
                "GEMINI_API_KEY is not configured. Set it in the backend .env file and restart the server."
            )

    @property
    def client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=settings.gemini_api_key)
        return self._client

    def _config(self, schema):
        from google.genai import types
        kw = {"response_mime_type": "application/json", "temperature": 0.1}
        if schema:
            kw["response_schema"] = schema
        return types.GenerateContentConfig(**kw)

    def _call(self, fn):
        from google.genai.errors import ClientError, ServerError
        for attempt in range(4):
            try:
                return fn()
            except (ServerError, ClientError) as e:
                if e.code in (429, 500, 503, 504) and attempt < 3:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise

    def transcribe(self, media_path, language_hint, part=1, known_roles=""):
        self.check_configured()
        cont = CONTINUATION.format(part=part, known=known_roles or "unknown") if part > 1 else ""
        prompt = TRANSCRIBE_PROMPT.format(language_hint=language_hint, continuation=cont)
        uploaded = self.client.files.upload(file=media_path)
        try:
            for _ in range(180):  # wait until processed (<= ~15 min)
                f = self.client.files.get(name=uploaded.name)
                state = getattr(f.state, "name", str(f.state))
                if state == "ACTIVE":
                    break
                if state == "FAILED":
                    raise RuntimeError("Gemini could not process the uploaded media")
                time.sleep(5)
            resp = self._call(lambda: self.client.models.generate_content(
                model=self.model, contents=[f, prompt], config=self._config(_TRANSCRIBE_SCHEMA)))
            return _loads(resp.text)
        finally:
            try:  # always remove the remote copy
                self.client.files.delete(name=uploaded.name)
            except Exception:
                pass

    def generate_json(self, prompt, schema=None):
        self.check_configured()
        resp = self._call(lambda: self.client.models.generate_content(
            model=self.model, contents=prompt, config=self._config(None)))
        return _loads(resp.text)
