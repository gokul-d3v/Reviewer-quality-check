from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.db import get_db
from app.core.deps import admin_only, any_user
from app.models import Interview, Reviewer, Role, User
from app.schemas import InterviewIn, InterviewOut, InterviewUpdate
from app.services.audit import audit

router = APIRouter(prefix="/api/interviews", tags=["interviews"])


def interview_out(i: Interview) -> InterviewOut:
    out = InterviewOut.model_validate(i)
    out.reviewer_name = i.reviewer.full_name if i.reviewer else None
    if i.recording and i.recording.evaluation:
        out.score = i.recording.evaluation.final_normalized_score
    return out


def can_access(user: User, reviewer_id: int) -> bool:
    return user.role != Role.REVIEWER or user.reviewer_id == reviewer_id


@router.get("", response_model=list[InterviewOut])
def list_interviews(q: str | None = None, reviewer_id: int | None = None, job_role: str | None = None,
                    language: str | None = None, archived: bool = False,
                    skip: int = 0, limit: int = Query(100, le=500),
                    db: Session = Depends(get_db), user: User = Depends(any_user)):
    qs = db.query(Interview).options(joinedload(Interview.reviewer), joinedload(Interview.recording)).filter(
        Interview.archived == archived)
    if user.role == Role.REVIEWER:
        qs = qs.filter(Interview.reviewer_id == user.reviewer_id)
    elif reviewer_id:
        qs = qs.filter(Interview.reviewer_id == reviewer_id)
    if q:
        like = f"%{q}%"
        qs = qs.filter(or_(Interview.interview_code.ilike(like), Interview.candidate_ref.ilike(like),
                           Interview.job_role.ilike(like)))
    if job_role:
        qs = qs.filter(Interview.job_role == job_role)
    if language:
        qs = qs.filter(Interview.language == language)
    return [interview_out(i) for i in qs.order_by(Interview.created_at.desc()).offset(skip).limit(limit).all()]


@router.post("", response_model=InterviewOut, status_code=201)
def create_interview(body: InterviewIn, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(admin_only)):
    if not db.get(Reviewer, body.reviewer_id):
        raise HTTPException(422, "Reviewer does not exist")
    if db.query(Interview).filter(Interview.interview_code == body.interview_code).first():
        raise HTTPException(409, "An interview with this ID already exists")
    i = Interview(**body.model_dump(), created_by=user.id)
    db.add(i)
    db.flush()
    audit(db, user, "create", "interview", i.id, request)
    db.commit()
    db.refresh(i)
    return interview_out(i)


def _get(db, iid, user) -> Interview:
    i = db.get(Interview, iid)
    if not i or not can_access(user, i.reviewer_id):
        raise HTTPException(404, "Interview not found")
    return i


@router.get("/{iid}", response_model=InterviewOut)
def get_interview(iid: int, db: Session = Depends(get_db), user: User = Depends(any_user)):
    return interview_out(_get(db, iid, user))


@router.put("/{iid}", response_model=InterviewOut)
def update_interview(iid: int, body: InterviewUpdate, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(admin_only)):
    i = _get(db, iid, user)
    data = body.model_dump(exclude_unset=True)
    if "reviewer_id" in data and not db.get(Reviewer, data["reviewer_id"]):
        raise HTTPException(422, "Reviewer does not exist")
    for k, v in data.items():
        setattr(i, k, v)
    audit(db, user, "archive" if data.get("archived") else "update", "interview", i.id, request)
    db.commit()
    db.refresh(i)
    return interview_out(i)


@router.delete("/{iid}")
def delete_interview(iid: int, request: Request, db: Session = Depends(get_db),
                     user: User = Depends(admin_only)):
    """Permanently delete an interview and any linked recording/evaluation data."""
    i = _get(db, iid, user)
    if i.recording:
        db.delete(i.recording)
        db.flush()
    audit(db, user, "delete", "interview", i.id, request, code=i.interview_code)
    db.delete(i)
    db.commit()
    return {"ok": True}
