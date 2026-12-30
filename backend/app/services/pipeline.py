"""Processing pipeline. Media files are temporary and always deleted when processing ends."""
import logging
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.ai.providers import get_provider, get_stt_provider
from app.ai.providers.base import ProviderNotConfigured
from app.core.config import settings
from app.core.db import SessionLocal
from app.models import ProcessingJob, Recording, RecStatus, Speaker, Transcript
from app.services import evaluations, evaluator, media
from app.services.url_safety import MANUAL_UPLOAD_MESSAGE, UnsafeURL, download

log = logging.getLogger("pipeline")
_sem = threading.Semaphore(settings.max_concurrent_jobs)
AUTO_CONFIRM_THRESHOLD = 0.85


def _set(db: Session, rec: Recording, status: str, msg: str | None = None, job: ProcessingJob | None = None):
    rec.status, rec.status_message = status, msg
    if job:
        job.stage = status
    db.commit()


def cleanup(path: str | None):
    if not path:
        return
    p = Path(path)
    try:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()
    except OSError:
        log.warning("Could not delete temp file %s", path)


def enqueue(recording_id: int, kind: str, work_dir: str | None = None, url: str | None = None):
    """Run in a background thread (or inline for tests). work_dir holds the temp media."""
    def target():
        with _sem:
            run_job(recording_id, kind, work_dir, url)
    if settings.run_jobs_inline:
        target()
    else:
        threading.Thread(target=target, daemon=True).start()


def run_job(recording_id: int, kind: str, work_dir: str | None, url: str | None):
    db = SessionLocal()
    job = None
    try:
        rec = db.get(Recording, recording_id)
        job = ProcessingJob(recording_id=recording_id, kind=kind, status="running", attempts=1,
                            started_at=datetime.now(timezone.utc))
        db.add(job)
        db.commit()
        if kind == "pipeline":
            _pipeline(db, rec, job, work_dir, url)
        else:
            _evaluate(db, rec, job)
        job.status = "done"
    except ProviderNotConfigured as e:
        db.rollback()
        _fail(db, recording_id, job, str(e))
    except Exception as e:  # noqa
        log.exception("Job failed")
        db.rollback()
        _fail(db, recording_id, job, f"{type(e).__name__}: {e}"[:500])
    finally:
        if job:
            job.finished_at = datetime.now(timezone.utc)
            try:
                db.commit()
            except Exception:
                db.rollback()
        cleanup(work_dir)  # video/audio never kept
        db.close()


def _fail(db: Session, rec_id: int, job: ProcessingJob | None, msg: str):
    rec = db.get(Recording, rec_id)
    if rec:
        rec.status, rec.status_message = RecStatus.FAILED, msg
    if job:
        job.status, job.error = "failed", msg
    db.commit()


def _find_media(work_dir: str | None) -> str | None:
    if not work_dir:
        return None
    files = [p for p in Path(work_dir).glob("source.*")]
    return str(files[0]) if files else None


def _pipeline(db: Session, rec: Recording, job: ProcessingJob, work_dir: str | None, url: str | None):
    stt = get_stt_provider()
    stt.check_configured()
    _set(db, rec, RecStatus.VALIDATING, None, job)
    if url:
        _set(db, rec, RecStatus.DOWNLOADING, None, job)
        dest = Path(work_dir) / "source.mp4"
        try:
            size, sha = download(url, dest, settings.max_upload_mb * 1024 * 1024)
        except (UnsafeURL, Exception) as e:  # noqa
            _set(db, rec, RecStatus.NEEDS_UPLOAD, f"{MANUAL_UPLOAD_MESSAGE} ({e})", job)
            return
        rec.size_bytes, rec.file_sha256 = size, sha
    src = _find_media(work_dir)
    if not src:
        raise RuntimeError("No media file available for processing")
    _set(db, rec, RecStatus.UPLOADED, None, job)
    rec.duration_seconds = media.duration_seconds(src)

    # --- transcription (chunked) ---
    _set(db, rec, RecStatus.TRANSCRIBING, None, job)
    chunks = media.extract_audio_chunks(src, Path(work_dir), settings.chunk_minutes * 60)
    hint = {"english": "English", "malayalam": "Malayalam", "auto": "auto-detect (English/Malayalam/mixed)"}.get(
        rec.interview.language, "auto-detect")
    segments, roles, langs = [], {}, []
    known = ""
    for idx, (path, offset) in enumerate(chunks, start=1):
        part = stt.transcribe(path, hint, part=idx, known_roles=known)
        langs.append(part.get("language", ""))
        for s in part.get("segments", []):
            try:
                segments.append({"start": float(s["start"]) + offset, "end": float(s["end"]) + offset,
                                 "speaker": str(s["speaker"]), "text": str(s["text"]).strip()})
            except (KeyError, TypeError, ValueError):
                continue
        for r in part.get("speaker_roles", []):
            cur = roles.get(r["label"])
            if not cur or float(r.get("confidence", 0)) > cur["confidence"]:
                roles[r["label"]] = {"role": r.get("role", "unknown"),
                                     "confidence": float(r.get("confidence", 0)), "reason": r.get("reason", "")}
        known = "; ".join(f"{k} = {v['role']}" for k, v in roles.items())
    segments.sort(key=lambda s: s["start"])
    if not segments:
        raise RuntimeError("The transcription returned no speech. Check the audio track.")
    lang = max(set(langs), key=langs.count) if langs else None
    rec.language_detected = lang
    if rec.transcript:
        db.delete(rec.transcript)
    rec.transcript = Transcript(
        segments=segments, language=lang, provider=stt.name,
        full_text="\n".join(f"{s['speaker']}: {s['text']}" for s in segments))
    db.commit()

    # --- speaker identification ---
    _set(db, rec, RecStatus.IDENTIFYING, None, job)
    for sp in list(rec.speakers):
        db.delete(sp)
    db.flush()
    labels = sorted({s["speaker"] for s in segments})
    for label in labels:
        r = roles.get(label, {"role": "unknown", "confidence": 0.0, "reason": ""})
        rec.speakers.append(Speaker(label=label, suggested_role=r["role"], role="unknown",
                                    confidence=r["confidence"], reason=r["reason"], confirmed=False))
    db.commit()
    sug = {sp.label: sp for sp in rec.speakers}
    reviewers = [s for s in sug.values() if s.suggested_role == "reviewer" and (s.confidence or 0) >= AUTO_CONFIRM_THRESHOLD]
    candidates = [s for s in sug.values() if s.suggested_role == "candidate" and (s.confidence or 0) >= AUTO_CONFIRM_THRESHOLD]
    if len(labels) == 2 and len(reviewers) == 1 and len(candidates) == 1:
        for s in sug.values():
            s.role, s.confirmed = s.suggested_role, True
        db.commit()
        _evaluate(db, rec, job)
    else:
        _set(db, rec, RecStatus.NEEDS_REVIEW,
             "Speaker roles are uncertain. Please confirm who is the Reviewer and who is the Candidate.", job)


def _evaluate(db: Session, rec: Recording, job: ProcessingJob):
    provider = get_provider()
    provider.check_configured()
    if not rec.transcript:
        raise RuntimeError("No transcript available. Evaluation requires a transcript.")
    roles = {s.label: s.role for s in rec.speakers if s.confirmed}
    if "reviewer" not in roles.values():
        raise RuntimeError("Speaker roles are not confirmed. Confirm the reviewer before evaluation.")
    _set(db, rec, RecStatus.EVALUATING, None, job)
    result = evaluator.evaluate(provider, rec.transcript.segments, roles,
                                rec.interview.job_role, rec.interview.language)
    ev = evaluations.save_evaluation(db, rec, result, provider.model)
    _set(db, rec, RecStatus.NEEDS_REVIEW if ev.needs_human_review else RecStatus.COMPLETED,
         "; ".join(ev.review_reasons) if ev.needs_human_review else None, job)
