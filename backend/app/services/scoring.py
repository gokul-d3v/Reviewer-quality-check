"""Rubric math. Weighted = (score/5) * weight. 'Not Assessable' categories are excluded, never zero."""


def clamp_score(s):
    if s is None:
        return None
    return max(0.0, min(5.0, round(float(s) * 2) / 2))  # 0.5 steps


def weighted(score: float | None, weight: int) -> float | None:
    return None if score is None else round(score / 5 * weight, 2)


def totals(items: list[tuple[float | None, int]]) -> dict:
    """items: [(effective_score_or_None, weight)] -> raw, normalized(0-100), coverage(0-1)."""
    raw = 0.0
    assessable_weight = 0
    total_weight = sum(w for _, w in items) or 1
    for score, w in items:
        if score is not None:
            raw += score / 5 * w
            assessable_weight += w
    normalized = round(raw / assessable_weight * 100, 1) if assessable_weight else None
    return {"raw": round(raw, 2) if assessable_weight else None, "normalized": normalized,
            "coverage": round(assessable_weight / total_weight, 2)}
