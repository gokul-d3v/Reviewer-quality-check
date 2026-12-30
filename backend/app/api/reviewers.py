from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import admin_only, staff
from app.models import Interview, Reviewer, User
from app.schemas import ReviewerIn, ReviewerOut
from app.services.audit import audit

router = APIRouter(prefix="/api/reviewers", tags=["reviewers"])


@router.get("", response_model=list[ReviewerOut])
def list_reviewers(q: str | None = None, status: str | None = None, department: str | None = None,
                   skip: int = 0, limit: int = Query(100, le=500),
                   db: Session = Depends(get_db), user: User = Depends(staff)):
    qs = db.query(Reviewer)
    if q:
        like = f"%{q}%"
        qs = qs.filter(or_(Reviewer.full_name.ilike(like), Reviewer.email.ilike(like),
                           Reviewer.reviewer_code.ilike(like)))
    if status:
        qs = qs.filter(Reviewer.status == status)
    if department:
        qs = qs.filter(Reviewer.department == department)
    return qs.order_by(Reviewer.full_name).offset(skip).limit(limit).all()


@router.post("", response_model=ReviewerOut, status_code=201)
def create_reviewer(body: ReviewerIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(admin_only)):
    if db.query(Reviewer).filter((Reviewer.reviewer_code == body.reviewer_code) | (Reviewer.email == body.email.lower())).first():
        raise HTTPException(409, "A reviewer with this ID or email already exists")
    r = Reviewer(**{**body.model_dump(), "email": body.email.lower()})
    db.add(r)
    db.flush()
    audit(db, user, "create", "reviewer", r.id, request)
    db.commit()
    return r


@router.get("/{rid}", response_model=ReviewerOut)
def get_reviewer(rid: int, db: Session = Depends(get_db), user: User = Depends(staff)):
    r = db.get(Reviewer, rid)
    if not r:
        raise HTTPException(404, "Reviewer not found")
    return r


@router.put("/{rid}", response_model=ReviewerOut)
def update_reviewer(rid: int, body: ReviewerIn, request: Request, db: Session = Depends(get_db),
                    user: User = Depends(admin_only)):
    r = db.get(Reviewer, rid)
    if not r:
        raise HTTPException(404, "Reviewer not found")
    clash = db.query(Reviewer).filter(Reviewer.id != rid).filter(
        (Reviewer.reviewer_code == body.reviewer_code) | (Reviewer.email == body.email.lower())).first()
    if clash:
        raise HTTPException(409, "Another reviewer already uses this ID or email")
    for k, v in body.model_dump().items():
        setattr(r, k, v.lower() if k == "email" else v)
    audit(db, user, "update", "reviewer", r.id, request)
    db.commit()
    return r


@router.delete("/{rid}")
def deactivate_reviewer(rid: int, request: Request, db: Session = Depends(get_db),
                        user: User = Depends(admin_only)):
    """Deactivates (soft delete) so interview history is preserved."""
    r = db.get(Reviewer, rid)
    if not r:
        raise HTTPException(404, "Reviewer not found")
    r.status = "inactive"
    audit(db, user, "deactivate", "reviewer", r.id, request)
    db.commit()
    return {"ok": True, "status": "inactive"}
