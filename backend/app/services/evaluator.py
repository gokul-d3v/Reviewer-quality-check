"""Two-stage interviewer evaluation with evidence verification."""
from app.ai.prompts import EXTRACT_PROMPT, SCORE_PROMPT
from app.ai.providers.base import AIProvider
from app.ai.rubric import PROMPT_VERSION, RUBRIC
from app.services.evidence import fmt_ts, verify_quote
from app.services.scoring import clamp_score, totals, weighted

ROLE_NAMES = {"reviewer": "Interviewer", "candidate": "Candidate"}


def format_transcript(segments: list[dict], roles: dict[str, str]) -> str:
    lines = []
    for s in segments:
        who = ROLE_NAMES.get(roles.get(s["speaker"], ""), "Other")
        lines.append(f"[{fmt_ts(s['start'])}] ({int(s['start'])}s) {who}: {s['text']}")
    return "\n".join(lines)


def evaluate(provider: AIProvider, segments: list[dict], roles: dict[str, str],
             job_role: str, language: str) -> dict:
    transcript = format_transcript(segments, roles)
    stage_a = provider.generate_json(EXTRACT_PROMPT.format(
        job_role=job_role, language=language, transcript=transcript))
    items = stage_a.get("items", []) or []
    items_txt = "\n".join(
        f"- [{i.get('type')}] @{i.get('timestamp_sec')}s: \"{i.get('quote')}\" ({i.get('note')})" for i in items
    ) or "(none)"
    rubric_txt = "\n".join(f"- {c['key']} ({c['name']}, weight {c['weight']}): {c['guide']}" for c in RUBRIC)
    stage_b = provider.generate_json(SCORE_PROMPT.format(
        job_role=job_role, language=language, rubric=rubric_txt, items=items_txt, transcript=transcript))

    reviewer_labels = {k for k, v in roles.items() if v == "reviewer"}
    reasons: list[str] = []
    returned = {c.get("key"): c for c in stage_b.get("categories", [])}
    cats = []
    for spec in RUBRIC:
        c = returned.get(spec["key"]) or {}
        assessable = bool(c.get("assessable", False)) and c.get("score") is not None
        score = clamp_score(c.get("score")) if assessable else None
        verified_ev, dropped = [], 0
        for e in c.get("evidence", []) or []:
            try:
                ts = float(e.get("timestamp_sec"))
            except (TypeError, ValueError):
                dropped += 1
                continue
            ok = verify_quote(segments, ts, str(e.get("quote", "")))
            if ok:
                verified_ev.append({"timestamp_sec": ts, "quote": e["quote"], "note": e.get("note", ""),
                                    "speaker": "reviewer", "verified": True})
            else:
                dropped += 1
        explanation = c.get("explanation", "")
        if assessable and not verified_ev:
            # a score without verifiable evidence is not acceptable
            assessable, score = False, None
            explanation = ("No verifiable transcript evidence was found for this category, so it was marked "
                           "Not Assessable. " + explanation)
            reasons.append(f"{spec['name']}: score removed (no verifiable evidence)")
        elif dropped:
            reasons.append(f"{spec['name']}: {dropped} cited evidence item(s) could not be verified and were removed")
        if not c:
            explanation = "The model returned no assessment for this category."
            reasons.append(f"{spec['name']}: missing from model output")
        cats.append({
            "key": spec["key"], "name": spec["name"], "max_score": spec["weight"],
            "score": score, "weighted_score": weighted(score, spec["weight"]),
            "assessable": assessable, "explanation": explanation,
            "strengths": c.get("strengths", []) or [], "improvements": c.get("improvements", []) or [],
            "confidence": c.get("confidence", "low") if c.get("confidence") in ("low", "medium", "high") else "low",
            "evidence": verified_ev,
        })

    t = totals([(c["score"], c["max_score"]) for c in cats])
    interviewer_turns = sum(1 for s in segments if s["speaker"] in reviewer_labels)
    if interviewer_turns < 5:
        reasons.append("Very little interviewer speech detected; scores may be unreliable")
    if t["coverage"] < 0.7:
        reasons.append(f"Only {int(t['coverage'] * 100)}% of the rubric was assessable")
    if any(c["confidence"] == "low" and c["assessable"] for c in cats):
        reasons.append("One or more categories have low confidence")

    return {
        "categories": cats, "raw": t["raw"], "normalized": t["normalized"], "coverage": t["coverage"],
        "summary": stage_b.get("summary", ""), "strengths": stage_b.get("strengths", []) or [],
        "improvements": stage_b.get("improvements", []) or [],
        "needs_human_review": bool(reasons), "review_reasons": reasons,
        "prompt_version": PROMPT_VERSION,
    }
