import numpy as np
MATCH, NEW = 0.70, 0.50  # uncalibrated: evaluate on labelled pairs

def decide(emb, known, poor=False, used=()):
    """known = [(animal_id, embedding)]. Returns (decision, animal_id, ranked)."""
    best = {}
    for aid, e in known:
        if aid not in used:
            best[aid] = max(float(np.dot(emb, e)), best.get(aid, -1.0))
    ranked = sorted(best.items(), key=lambda x: -x[1])
    top = ranked[0] if ranked else None
    if poor or (top and NEW <= top[1] < MATCH):
        return "review", None, ranked[:3]
    if top and top[1] >= MATCH:
        return "matched", top[0], ranked[:3]
    return "new", None, ranked[:3]
