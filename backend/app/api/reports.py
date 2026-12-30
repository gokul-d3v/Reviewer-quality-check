from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import any_user, staff
from app.models import Recording, Role, User
from app.reports import build_excel, build_pdf
from app.services.audit import audit

router = APIRouter(prefix="/api/reports", tags=["reports"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _rec(db, rid, user) -> Recording:
    r = db.get(Recording, rid)
    if not r or (user.role == Role.REVIEWER and r.interview.reviewer_id != user.reviewer_id):
        raise HTTPException(404, "Recording not found")
    if not r.evaluation:
        raise HTTPException(409, "No evaluation available yet for this recording")
    return r


@router.get("/export/excel")
def export_all(request: Request, db: Session = Depends(get_db), user: User = Depends(staff)):
    recs = db.query(Recording).all()
    audit(db, user, "export_excel_all", "report", None, request)
    db.commit()
    return Response(build_excel(recs), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="interviewer-evaluations.xlsx"'})


@router.get("/{rid}/pdf")
def pdf(rid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(any_user)):
    r = _rec(db, rid, user)
    audit(db, user, "export_pdf", "recording", rid, request)
    db.commit()
    return Response(build_pdf(r), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="report-{r.interview.interview_code}.pdf"'})


@router.get("/{rid}/excel")
def excel(rid: int, request: Request, db: Session = Depends(get_db), user: User = Depends(any_user)):
    r = _rec(db, rid, user)
    audit(db, user, "export_excel", "recording", rid, request)
    db.commit()
    return Response(build_excel([r]), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="report-{r.interview.interview_code}.xlsx"'})
