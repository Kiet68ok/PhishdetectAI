"""Read the original model score from a saved decision, without new inference."""
import math


def stored_score(scan, analysis: dict | None) -> float:
    """Older SQL columns round to six decimals; the JSON snapshot is lossless.

    Prefer the matching model's snapshot so history/detail show the same score
    as the initial response, including decisions very close to a threshold.
    Demo and feed rows, or older rows without a snapshot, retain their DB score.
    """
    if isinstance(analysis, dict):
        version = scan.model_version or ""
        provider = analysis.get("provider")
        score = (analysis.get("risk_score") if provider == "c3_url" and version.startswith("c3-url:")
                 else analysis.get("score") if provider == "c3" and version.startswith("c3:") else None)
        if (not isinstance(score, bool) and isinstance(score, (float, int))
                and math.isfinite(score) and 0 <= score <= 1):
            return float(score)
    return float(scan.confidence_score)
