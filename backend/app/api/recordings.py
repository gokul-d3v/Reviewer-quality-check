import hashlib
import shutil
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import admin_only, any_user, staff
from app.api.interviews import interview_out
from app.models import Interview, Recording, RecStatus, Reviewer, Role, Speaker, User
from app.schemas import (ImportLinkIn, RecordingDetail, RecordingOut, ReviewIn, SegmentOut, SpeakerConfirmIn)
from app.ai.providers.base import ProviderNotConfigured
from app.services import pipeline
from app.services.audit import audit
from app.services.evaluations import recompute
from app.services.url_safety import (MANUAL_UPLOAD_MESSAGE, UnsafeURL, probe, url_hash, validate_url)

router = APIRouter(prefix="/api/recordings", tags=["recordings"])
REPLACEABLE = (RecStatus.FAILED, RecStatus.NEEDS_UPLOAD)

# magic-number sniffing: MP4/MOV/M4V ('ftyp' at 4), Matroska/WebM (EBML), AVI (RIFF....AVI)
def _looks_like_video(head: bytes) -> bool:
    return (head[4:8] == b"ftyp" or head[:4] == b"\x1a\x45\xdf\xa3"
            or (head[:4] == b"RIFF" and head[8:12] == b"AVI ")
            or head[4:8] in (b"moov", b"mdat", b"free", b"wide", b"skip"))


def rec_out(r: Recording) -> RecordingOut:
    o = RecordingOut.model_validate(r)
    o.interview_code = r.interview.interview_code
    o.reviewer_name = r.interview.reviewer.full_name if r.interview.reviewer else None
    o.job_role = r.interview.job_role
    o.score = r.evaluation.final_normalized_score if r.evaluation else None
    o.needs_upload = r.status == RecStatus.NEEDS_UPLOAD
    return o


def _get(db: Session, rid: int, user: User) -> Recording:
    r = db.get(Recording, rid)
    if not r or (user.role == Role.REVIEWER and r.interview.reviewer_id != user.reviewer_id):
        raise HTTPException(404, "Recording not found")
    return r


def _preflight():
    try:
        pipeline.get_stt_provider().check_configured()
        pipeline.get_provider().check_configured()
    except ProviderNotConfigured as e:
        raise HTTPException(503, str(e))


def resolve_reviewer(db: Session, reviewer_id: int | None, name: str | None) -> int:
    """Use an existing reviewer by id or name; auto-create a minimal one for a new name."""
    if reviewer_id:
        return reviewer_id
    name = (name or "").strip()
    if not name:
        raise HTTPException(422, "Reviewer name is required")
    r = db.query(Reviewer).filter(func.lower(Reviewer.full_name) == name.lower()).first()
    if r:
        return r.id
    token = uuid.uuid4().hex[:8]
    r = Reviewer(reviewer_code=f"R-{token}", full_name=name[:255], email=f"{token}@pending.local")
    db.add(r)
    db.flush()
    return r.id


def auto_code() -> str:
    return "INT-" + uuid.uuid4().hex[:8].upper()


def _prepare_interview(db: Session, user: User, reviewer_id: int, code: str, candidate_ref: str,
                       job_role: str, language: str, interview_date: date | None,
                       url: str | None = None) -> Interview:
    reviewer = db.get(Reviewer, reviewer_id)
    if not reviewer:
        raise HTTPException(422, "Reviewer does not exist")
    if reviewer.status != "active":
        raise HTTPException(422, "Reviewer is inactive")
    itv = db.query(Interview).filter(Interview.interview_code == code).first()
    if itv:
        if itv.reviewer_id != reviewer_id:
            raise HTTPException(409, "This interview ID belongs to a different reviewer")
        old = itv.recording
        if old:
            if old.status in REPLACEABLE:
                db.delete(old)
                db.flush()
            else:
                raise HTTPException(409, "This interview already has a recording that is being processed "
                                         "or has been processed. Duplicate processing is not allowed.")
        itv.recording_url = url or itv.recording_url
    else:
        itv = Interview(interview_code=code, reviewer_id=reviewer_id, candidate_ref=candidate_ref,
                        job_role=job_role, language=language, interview_date=interview_date,
                        recording_url=url, created_by=user.id)
        db.add(itv)
        db.flush()
    return itv


@router.post("/import-link", response_model=RecordingOut, status_code=201)
def import_link(body: ImportLinkIn, request: Request, db: Session = Depends(get_db),
                user: User = Depends(admin_only)):
    try:
        url = validate_url(body.url)
    except UnsafeURL as e:
        raise HTTPException(422, str(e))
    h = url_hash(url)
    dup = db.query(Recording).filter(Recording.url_hash == h, Recording.status.notin_(REPLACEABLE)).first()
    if dup:
        raise HTTPException(409, "This recording link has already been submitted")
    p = probe(url)
    if p.kind == "media":
        _preflight()
    rid_ = resolve_reviewer(db, body.reviewer_id, body.reviewer_name)
    itv = _prepare_interview(db, user, rid_, body.interview_code or auto_code(), body.candidate_ref,
                             body.job_role, body.language, body.interview_date, url)
    rec = Recording(interview_id=itv.id, source="link", source_url=url, url_hash=h, status=RecStatus.SUBMITTED)
    db.add(rec)
    db.flush()
    if p.kind == "media":
        work = Path(settings.temp_dir) / uuid.uuid4().hex
        work.mkdir(parents=True, exist_ok=True)
        audit(db, user, "import_link", "recording", rec.id, request, probe="media")
        db.commit()
        pipeline.enqueue(rec.id, "pipeline", str(work), url=p.final_url or url)
    else:
        rec.status = RecStatus.NEEDS_UPLOAD
        rec.status_message = MANUAL_UPLOAD_MESSAGE if p.kind == "page" else f"{MANUAL_UPLOAD_MESSAGE} ({p.detail})"
        audit(db, user, "import_link", "recording", rec.id, request, probe=p.kind)
        db.commit()
    db.refresh(rec)
    return rec_out(rec)


@router.post("/upload", response_model=RecordingOut, status_code=201)
def upload(request: Request, reviewer_id: int | None = Form(None), reviewer_name: str | None = Form(None),
           interview_code: str | None = Form(None), candidate_ref: str = Form("N/A"),
           job_role: str = Form("Technical Interview"), language: str = Form("auto"),
           interview_date: date | None = Form(None), file: UploadFile = File(...),
           db: Session = Depends(get_db), user: User = Depends(admin_only)):
    if language not in ("english", "malayalam", "auto"):
        raise HTTPException(422, "language must be english, malayalam or auto")
    name = file.filename or ""
    ext = Path(name).suffix.lstrip(".").lower()
    if ext not in settings.extensions:
        raise HTTPException(415, f"Unsupported file type. Allowed: {', '.join(sorted(settings.extensions)).upper()}")
    _preflight()
    # cheap duplicate check before streaming a large file
    if not reviewer_id and not (reviewer_name or "").strip():
        raise HTTPException(422, "Reviewer name is required")
    interview_code = interview_code or auto_code()
    existing = db.query(Interview).filter(Interview.interview_code == interview_code).first()
    if existing and existing.recording and existing.recording.status not in REPLACEABLE:
        raise HTTPException(409, "This interview already has a recording. Duplicate processing is not allowed.")

    work = Path(settings.temp_dir) / uuid.uuid4().hex
    work.mkdir(parents=True, exist_ok=True)
    dest = work / f"source.{ext}"
    max_bytes = settings.max_upload_mb * 1024 * 1024
    h, size, head = hashlib.sha256(), 0, b""
    try:
        with open(dest, "wb") as f:
            while chunk := file.file.read(1024 * 1024):
                if not head:
                    head = chunk[:16]
                    if not _looks_like_video(head):
                        raise HTTPException(415, "File content does not look like a supported video")
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, f"File exceeds the {settings.max_upload_mb} MB limit")
                h.update(chunk)
                f.write(chunk)
        if size == 0:
            raise HTTPException(422, "The uploaded file is empty")
        sha = h.hexdigest()
        if db.query(Recording).filter(Recording.file_sha256 == sha, Recording.status.notin_(REPLACEABLE)).first():
            raise HTTPException(409, "This exact video file has already been uploaded")
        reviewer_id = resolve_reviewer(db, reviewer_id, reviewer_name)
        itv = _prepare_interview(db, user, reviewer_id, interview_code, candidate_ref, job_role, language,
                                 interview_date)
        rec = Recording(interview_id=itv.id, source="upload", original_filename=Path(name).name[:255],
                        size_bytes=size, file_sha256=sha, status=RecStatus.UPLOADED)
        db.add(rec)
        db.flush()
        audit(db, user, "upload", "recording", rec.id, request, size=size)
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(work, ignore_errors=True)
        raise
    pipeline.enqueue(rec.id, "pipeline", str(work))
    db.refresh(rec)
    return rec_out(rec)


@router.get("", response_model=list[RecordingOut])
def list_recordings(status: str | None = None, reviewer_id: int | None = None,
                    skip: int = 0, limit: int = Query(100, le=500),
                    db: Session = Depends(get_db), user: User = Depends(any_user)):
    qs = db.query(Recording).options(joinedload(Recording.interview).joinedload(Interview.reviewer),
                                     joinedload(Recording.evaluation)).join(Interview)
    if user.role == Role.REVIEWER:
        qs = qs.filter(Interview.reviewer_id == user.reviewer_id)
    elif reviewer_id:
        qs = qs.filter(Interview.reviewer_id == reviewer_id)
    if status:
        qs = qs.filter(Recording.status == status)
    return [rec_out(r) for r in qs.order_by(Recording.created_at.desc()).offset(skip).limit(limit).all()]


@router.get("/{rid}", response_model=RecordingDetail)
def get_recording(rid: int, db: Session = Depends(get_db), user: User = Depends(any_user)):
    r = _get(db, rid, user)
    d = RecordingDetail.model_validate(r)
    base = rec_out(r)
    for k in ("interview_code", "reviewer_name", "job_role", "score", "needs_upload"):
        setattr(d, k, getattr(base, k))
    d.interview = interview_out(r.interview)
    d.segments = [SegmentOut(**s) for s in (r.transcript.segments if r.transcript else [])]
    return d


@router.get("/{rid}/status")
def get_status(rid: int, db: Session = Depends(get_db), user: User = Depends(any_user)):
    r = _get(db, rid, user)
    return {"id": r.id, "status": r.status, "message": r.status_message,
            "needs_upload": r.status == RecStatus.NEEDS_UPLOAD,
            "has_transcript": r.transcript is not None, "has_evaluation": r.evaluation is not None,
            "updated_at": r.updated_at}


@router.post("/{rid}/transcribe")
def transcribe(rid: int, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    r = _get(db, rid, user)
    if r.transcript:
        return {"status": r.status, "message": "Transcript already exists."}
    raise HTTPException(409, "Transcription starts automatically after upload. Videos are not stored, "
                             "so to retry please upload the video again.")


@router.post("/{rid}/identify-speakers", response_model=RecordingDetail)
def identify_speakers(rid: int, body: SpeakerConfirmIn, request: Request, db: Session = Depends(get_db),
                      user: User = Depends(admin_only)):
    """Confirm speaker -> role mapping, then start evaluation."""
    r = _get(db, rid, user)
    if not r.transcript:
        raise HTTPException(409, "No transcript yet")
    labels = {s.label for s in r.speakers}
    if set(body.mapping) != labels:
        raise HTTPException(422, f"Mapping must include exactly these speakers: {sorted(labels)}")
    if list(body.mapping.values()).count("reviewer") < 1:
        raise HTTPException(422, "At least one speaker must be the Reviewer")
    for s in r.speakers:
        s.role, s.confirmed = body.mapping[s.label], True
    audit(db, user, "confirm_speakers", "recording", r.id, request, mapping=body.mapping)
    db.commit()
    pipeline.enqueue(r.id, "evaluate")
    return get_recording(rid, db, user)


@router.post("/{rid}/evaluate", response_model=RecordingOut)
def evaluate(rid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    r = _get(db, rid, user)
    if not r.transcript:
        raise HTTPException(409, "Evaluation requires a transcript")
    if not any(s.confirmed and s.role == "reviewer" for s in r.speakers):
        raise HTTPException(409, "Confirm speaker roles before evaluation")
    if r.status in (RecStatus.EVALUATING,):
        raise HTTPException(409, "Evaluation already in progress")
    _preflight()
    audit(db, user, "evaluate", "recording", r.id, request)
    db.commit()
    pipeline.enqueue(r.id, "evaluate")
    db.refresh(r)
    return rec_out(r)


@router.put("/{rid}/review", response_model=RecordingDetail)
def human_review(rid: int, body: ReviewIn, request: Request, db: Session = Depends(get_db),
                 user: User = Depends(staff)):
    r = _get(db, rid, user)
    ev = r.evaluation
    if not ev:
        raise HTTPException(409, "No evaluation to review")
    cats = {c.key: c for c in ev.categories}
    for o in body.overrides:
        c = cats.get(o.key)
        if not c:
            raise HTTPException(422, f"Unknown category {o.key}")
        if o.human_score is not None and not (o.override_reason or "").strip():
            raise HTTPException(422, f"A reason is required to override {c.name}")
        c.human_score = None if o.human_score is None else round(o.human_score * 2) / 2
        c.override_reason = o.override_reason
        c.weighted_score = None if c.human_score is None and c.score is None else round(
            (c.human_score if c.human_score is not None else c.score) / 5 * c.max_score, 2)
    ev.human_notes = body.human_notes
    recompute(ev)
    if body.mark_reviewed:
        ev.review_status = "reviewed"
        ev.needs_human_review = False
        r.status, r.status_message = RecStatus.COMPLETED, None
    audit(db, user, "human_review", "evaluation", ev.id, request)
    db.commit()
    return get_recording(rid, db, user)


@router.delete("/{rid}")
def delete_recording_data(rid: int, request: Request, db: Session = Depends(get_db),
                          user: User = Depends(admin_only)):
    """Removes the recording and all derived data (transcript, scores, evidence)."""
    r = _get(db, rid, user)
    audit(db, user, "delete_recording_data", "recording", r.id, request)
    db.delete(r)
    db.commit()
    return {"ok": True}
