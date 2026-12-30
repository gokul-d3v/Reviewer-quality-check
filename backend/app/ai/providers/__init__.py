from app.ai.providers.base import AIProvider
from app.core.config import settings


def get_provider() -> AIProvider:
    """LLM provider adapter factory. Add new providers here (selected via env)."""
    name = settings.llm_provider.lower()
    if name == "gemini":
        from app.ai.providers.gemini import GeminiProvider
        return GeminiProvider()
    raise ValueError(f"Unknown AI provider: {name}")


def get_stt_provider() -> AIProvider:
    """Speech-to-text provider adapter factory (selected via STT_PROVIDER)."""
    name = settings.stt_provider.lower()
    if name in ("cohere", "cohere-transcribe"):
        from app.ai.providers.cohere_transcribe import CohereTranscribeProvider
        return CohereTranscribeProvider(llm=get_provider())
    if name in ("groq", "groq-whisper"):
        from app.ai.providers.groq_whisper import GroqWhisperProvider
        return GroqWhisperProvider(llm=get_provider())
    if name in ("whisper", "whisper-hf", "huggingface"):
        from app.ai.providers.whisper_hf import WhisperHFProvider
        return WhisperHFProvider(llm=get_provider())
    if name == "gemini":
        return get_provider()
    raise ValueError(f"Unknown STT provider: {name}")
