from sqlalchemy.orm import Session

from app.models import Evaluation, EvaluationCategory, EvaluationEvidence
from app.services.scoring import totals


def effective_score(cat: EvaluationCategory) -> float | None:
    return cat.human_score if cat.human_score is not None else cat.score


def recompute(ev: Evaluation) -> None:
    """Final score from AI score or human override."""
    t = totals([(effective_score(c), c.max_score) for c in ev.categories])
    ev.final_raw_score, ev.final_normalized_score, ev.coverage = t["raw"], t["normalized"], t["coverage"]


def save_evaluation(db: Session, recording, result: dict, model: str) -> Evaluation:
    if recording.evaluation:
        db.delete(recording.evaluation)
        db.flush()
    ev = Evaluation(
        recording_id=recording.id, interview_id=recording.interview_id,
        reviewer_id=recording.interview.reviewer_id,
        ai_raw_score=result["raw"], ai_normalized_score=result["normalized"],
        coverage=result["coverage"], summary=result["summary"], strengths=result["strengths"],
        improvements=result["improvements"], needs_human_review=result["needs_human_review"],
        review_reasons=result["review_reasons"], model=model, prompt_version=result["prompt_version"],
    )
    for c in result["categories"]:
        cat = EvaluationCategory(
            key=c["key"], name=c["name"], max_score=c["max_score"], score=c["score"],
            weighted_score=c["weighted_score"], assessable=c["assessable"], explanation=c["explanation"],
            strengths=c["strengths"], improvements=c["improvements"], confidence=c["confidence"])
        for e in c["evidence"]:
            cat.evidence.append(EvaluationEvidence(**e))
        ev.categories.append(cat)
    recompute(ev)
    db.add(ev)
    db.flush()
    return ev
