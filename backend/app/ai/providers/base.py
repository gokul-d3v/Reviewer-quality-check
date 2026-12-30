from abc import ABC, abstractmethod


class ProviderNotConfigured(RuntimeError):
    pass


class AIProvider(ABC):
    name = "base"
    model = ""

    @abstractmethod
    def check_configured(self) -> None:
        """Raise ProviderNotConfigured with a clear message if keys are missing."""

    @abstractmethod
    def transcribe(self, media_path: str, language_hint: str, part: int = 1, known_roles: str = "") -> dict:
        """-> {"language", "segments":[{start,end,speaker,text}], "speaker_roles":[{label,role,confidence,reason}]}
        Timestamps relative to the given file."""

    @abstractmethod
    def generate_json(self, prompt: str, schema: dict | None = None) -> dict:
        """Text -> parsed JSON."""
