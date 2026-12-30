"""Media helpers. Without FFmpeg, the original file is sent directly to the cloud provider."""
from pathlib import Path


def has_ffmpeg() -> bool:
    return False


def duration_seconds(path: str) -> float | None:
    return None


def extract_audio_chunks(src: str, workdir: Path, chunk_seconds: int) -> list[tuple[str, float]]:
    return [(src, 0.0)]
