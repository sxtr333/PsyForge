"""Descriptive transitions on repeated situations in held-out lives only."""
from collections import defaultdict, deque

from . import studies


def transitions(rows, n_branches):
    """Each three consecutive exposures to one situation form a sliding window."""
    totals = [dict(triples=0, changed=0, returned=0, retained=0, other=0,
                   after=0, after_returns=0, example=None) for _ in range(n_branches)]
    history = defaultdict(lambda: deque(maxlen=3))
    for seed, branch, scenario, episode, phase, action, load in rows:
        recent = history[seed, branch, scenario]
        recent.append(dict(episode=episode, action=action, load=load))
        if len(recent) < 3:
            continue
        a, b, c = recent
        counts = totals[branch]
        counts["triples"] += 1
        if a["action"] == b["action"]:
            continue
        counts["changed"] += 1
        counts["after"] += int(phase == "после")
        if c["action"] == a["action"]:
            counts["returned"] += 1
            counts["after_returns"] += int(phase == "после")
            if counts["example"] is None:
                counts["example"] = dict(seed=seed, sequence=list(recent))
        elif c["action"] == b["action"]:
            counts["retained"] += 1
        else:
            counts["other"] += 1
    return totals


def report(db):
    studies.integrity(db)
    metadata = studies.manifest(db)
    rows = db.execute("""
        SELECT seed, branch, scenario, episode, phase, action, load
        FROM observations WHERE partition = 'validation'
        ORDER BY seed, branch, episode
    """)
    return dict(study=metadata["id"], branches=transitions(rows, len(metadata["methods"])))
