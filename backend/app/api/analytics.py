from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.deps import any_user, staff
from app.models import Evaluation, Interview, Recording, RecStatus, Reviewer, Role, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _avg(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def _reviewer_stats(db: Session, r: Reviewer, evs: list[Evaluation]) -> dict:
    scored = [e for e in evs if e.final_normalized_score is not None]
    cats = defaultdict(list)
    for e in scored:
        for c in e.categories:
            s = c.human_score if c.human_score is not None else c.score
            if s is not None:
                cats[(c.key, c.name, c.max_score)].append(s / 5 * 100)
    cat_avgs = [{"key": k[0], "name": k[1], "max_score": k[2], "avg_percent": _avg(v), "samples": len(v)}
                for k, v in cats.items()]
    trend = [{"date": e.created_at.date().isoformat(), "score": e.final_normalized_score,
              "interview_id": e.interview_id}
             for e in sorted(scored, key=lambda e: e.created_at)]
    weakest = sorted([c for c in cat_avgs if c["avg_percent"] is not None], key=lambda c: c["avg_percent"])[:3]
    roles = Counter(db.get(Interview, e.interview_id).job_role for e in scored)
    n = len(scored)
    return {
        "reviewer_id": r.id, "reviewer_code": r.reviewer_code, "full_name": r.full_name,
        "department": r.department, "status": r.status,
        "total_interviews": db.query(Interview).filter(Interview.reviewer_id == r.id, Interview.archived.is_(False)).count(),
        "evaluated": n,
        "average_score": _avg([e.final_normalized_score for e in scored]),
        "highest_score": max((e.final_normalized_score for e in scored), default=None),
        "lowest_score": min((e.final_normalized_score for e in scored), default=None),
        "category_averages": cat_avgs, "trend": trend,
        "improvement_areas": [c["name"] for c in weakest],
        "job_roles": dict(roles),
        "sample_sufficient": n >= settings.min_reviewer_sample,
        "min_sample": settings.min_reviewer_sample,
    }


def _evals_by_reviewer(db: Session) -> dict[int, list[Evaluation]]:
    out = defaultdict(list)
    for e in db.query(Evaluation).all():
        out[e.reviewer_id].append(e)
    return out


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(staff)):
    interviews = db.query(Interview).filter(Interview.archived.is_(False)).all()
    recs = db.query(Recording).all()
    evs = db.query(Evaluation).all()
    scored = [e for e in evs if e.final_normalized_score is not None]
    by_status = Counter(r.status for r in recs)
    processed = by_status[RecStatus.COMPLETED] + by_status[RecStatus.NEEDS_REVIEW]
    pending = sum(v for k, v in by_status.items() if k not in (RecStatus.COMPLETED, RecStatus.NEEDS_REVIEW, RecStatus.FAILED))
    monthly = Counter((i.interview_date or i.created_at.date()).strftime("%Y-%m") for i in interviews)
    cat = defaultdict(list)
    for e in scored:
        for c in e.categories:
            s = c.human_score if c.human_score is not None else c.score
            if s is not None:
                cat[c.name].append(s / 5 * 100)
    bins = [0] * 5  # 0-20,20-40,...
    for e in scored:
        bins[min(int(e.final_normalized_score // 20), 4)] += 1
    by_rev = _evals_by_reviewer(db)
    reviewers = db.query(Reviewer).all()
    return {
        "kpis": {
            "total_interviews": len(interviews),
            "total_reviewers": len(reviewers),
            "interviews_processed": processed,
            "pending_evaluations": pending,
            "average_score": _avg([e.final_normalized_score for e in scored]),
            "requiring_human_review": sum(1 for e in evs if e.needs_human_review and e.review_status != "reviewed"),
        },
        "reviewer_performance": [
            {"reviewer": r.full_name, "average_score": _avg([e.final_normalized_score for e in by_rev.get(r.id, [])]),
             "evaluated": len([e for e in by_rev.get(r.id, []) if e.final_normalized_score is not None])}
            for r in reviewers if by_rev.get(r.id)],
        "monthly_trends": [{"month": k, "interviews": v} for k, v in sorted(monthly.items())],
        "category_performance": [{"category": k, "avg_percent": _avg(v)} for k, v in cat.items()],
        "score_distribution": [{"range": f"{i*20}-{i*20+20 if i < 4 else 100}", "count": c} for i, c in enumerate(bins)],
        "processing_status": [{"status": k, "count": v} for k, v in by_status.items()],
        "min_sample": settings.min_reviewer_sample,
    }


@router.get("/reviewers")
def reviewers(db: Session = Depends(get_db), user: User = Depends(staff)):
    by_rev = _evals_by_reviewer(db)
    rows = [_reviewer_stats(db, r, by_rev.get(r.id, [])) for r in db.query(Reviewer).order_by(Reviewer.full_name)]
    all_roles = {role for r in rows for role in r["job_roles"]}
    comparable_note = None
    if len(all_roles) > 1:
        comparable_note = ("Reviewers were evaluated on different job roles; compare scores with caution.")
    elif any(not r["sample_sufficient"] for r in rows if r["evaluated"]):
        comparable_note = f"Some reviewers have fewer than {settings.min_reviewer_sample} evaluated interviews; ranking is disabled for them."
    return {"reviewers": rows, "note": comparable_note, "min_sample": settings.min_reviewer_sample}


@router.get("/reviewers/{rid}")
def reviewer_profile(rid: int, db: Session = Depends(get_db), user: User = Depends(any_user)):
    if user.role == Role.REVIEWER and user.reviewer_id != rid:
        raise HTTPException(404, "Reviewer not found")
    r = db.get(Reviewer, rid)
    if not r:
        raise HTTPException(404, "Reviewer not found")
    evs = db.query(Evaluation).filter(Evaluation.reviewer_id == rid).all()
    data = _reviewer_stats(db, r, evs)
    data["history"] = [{
        "interview_id": i.id, "interview_code": i.interview_code, "job_role": i.job_role,
        "candidate_ref": i.candidate_ref, "date": (i.interview_date or i.created_at.date()).isoformat(),
        "status": i.recording.status if i.recording else None,
        "recording_id": i.recording.id if i.recording else None,
        "score": i.recording.evaluation.final_normalized_score if i.recording and i.recording.evaluation else None,
    } for i in db.query(Interview).filter(Interview.reviewer_id == rid).order_by(Interview.created_at.desc()).all()]
    return data
