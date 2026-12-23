"""Independent aggregate-only Twin-2K-500 cross-check, after prediction lock."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


class InvalidInput(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise InvalidInput(message)


def table(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        names = reader.fieldnames or []
        require(len(names) == len(set(names)) and {"pid", *columns} <= set(names),
                "missing or duplicate column")
        out = {}
        for row in reader:
            pid = row["pid"]
            require(pid and pid.strip() and pid not in out, "missing or duplicate pid")
            require(None not in row and None not in row.values(), "irregular CSV row")
            out[pid] = {key: row[key] for key in columns}
    require(len(out) == 2058, "unexpected participant count")
    return out


def forecast(variant, rating, items, y_train):
    # The interface deliberately accepts only the training outcomes.
    cut = len(y_train)
    n = len(variant)
    p1 = np.empty(n)
    p2 = (rating >= 5).astype(float)
    p3 = np.empty(n)
    centered = np.empty_like(items, dtype=float)
    donor = np.arange(n)
    for v in (161, 162):
        in_variant = variant == v
        train = in_variant[:cut]
        require(train.any(), "missing variant in training")
        rate = y_train[train].mean()
        fallback = items[:cut][train].mean(axis=0)
        p1[in_variant] = rate
        for position in range(1, 8):
            group = in_variant & (rating == position)
            fit = group[:cut]
            p3[group] = (y_train[fit].sum() + 10 * rate) / (fit.sum() + 10)
            means = items[:cut][fit].mean(axis=0) if fit.any() else fallback
            centered[group] = items[group] - means
            test = np.flatnonzero(group[cut:]) + cut
            donor[test] = np.roll(test, -1)

    # Least squares with 20 pseudo-observations, each penalizing one
    # coefficient by 10**2. No intercept or rescaling of the items.
    design = np.vstack([centered[:cut], 10.0 * np.eye(20)])
    response = np.concatenate([y_train - p3[:cut], np.zeros(20)])
    beta = np.linalg.lstsq(design, response, rcond=None)[0]
    p4 = np.clip(p3[cut:] + centered[cut:] @ beta, 0, 1)
    p5 = np.clip(p3[cut:] + centered[donor[cut:]] @ beta, 0, 1)
    return np.vstack([p1[cut:], p2[cut:], p3[cut:], p4, p5])


def summarize(pred, actual, variant):
    loss = np.square(pred - actual)
    require(np.isfinite(loss).all(), "non-finite score")
    require(set(variant) == {161, 162}, "missing test variant")
    result = {"mean_brier": loss.mean(axis=1).tolist(), "deltas": {}}
    for a, b in ((4, 3), (3, 1), (3, 2), (4, 5)):
        diff = loss[a - 1] - loss[b - 1]
        loo = (diff.sum() - diff) / (len(diff) - 1)
        result["deltas"][f"{a}-{b}"] = {
            "mean": float(diff.mean()),
            "QID161": float(diff[variant == 161].mean()),
            "QID162": float(diff[variant == 162].mean()),
            "improved": int((diff < 0).sum()),
            "worsened": int((diff > 0).sum()),
            "tied": int((diff == 0).sum()),
            "loo_min": float(loo.min()),
            "loo_max": float(loo.max()),
        }
    return result


def schema(path):
    with path.open(encoding="utf-8-sig") as stream:
        catalog = json.load(stream)
    scales = {}
    item_keys = [f"QID232_{i}" for i in range(1, 21)]
    for qid, size in (("QID161", 7), ("QID162", 7), ("QID232", 5)):
        rows = [q for q in catalog if q.get("QuestionID") == qid]
        require(len(rows) == 1, "invalid catalog question count")
        q = rows[0]
        labels = [q[k] for k in ("Options", "Columns")
                  if isinstance(q.get(k), list) and len(q[k]) == size]
        require(len(labels) == 1 and len(set(labels[0])) == size
                and all(isinstance(s, str) and s.strip() for s in labels[0]),
                "ambiguous catalog labels")
        scales[qid] = {s: i for i, s in enumerate(labels[0], start=1)}
        expected = [qid] if size == 7 else item_keys
        require(q["csv_columns"] == expected, "unexpected catalog columns")
    return scales, item_keys


def run(folder):
    scales, item_keys = schema(folder / "question_catalog.json")
    questions = ["QID161", "QID162"]
    early = table(folder / "wave1_3_response_label.csv", questions + item_keys)
    late = table(folder / "wave4_response_label.csv", questions)
    require(early.keys() == late.keys(), "participant sets differ")

    def order(pid):
        return hashlib.sha256(("psyforge-twin-1:" + pid).encode("utf-8")).hexdigest()

    ids = sorted(early, key=order)
    keys = []
    ratings = []
    items = []
    for pid in ids:
        answered = [q for q in questions if early[pid][q] != ""]
        require(len(answered) == 1 and
                answered == [q for q in questions if late[pid][q] != ""],
                "missing, multiple or changed variants")
        q = answered[0]
        require(early[pid][q] in scales[q] and late[pid][q] in scales[q],
                "invalid rating")
        require(all(early[pid][k] in scales["QID232"] for k in item_keys),
                "invalid early item")
        keys.append(q)
        ratings.append(scales[q][early[pid][q]])
        items.append([scales["QID232"][early[pid][k]] for k in item_keys])

    variant = np.array([int(q[3:]) for q in keys])

    def outcomes(start, end):
        return np.array([scales[q][late[pid][q]] >= 5
                         for pid, q in zip(ids[start:end], keys[start:end])], dtype=float)

    pred = forecast(variant, np.array(ratings), np.array(items), outcomes(0, 1029))
    return summarize(pred, outcomes(1029, 2058), variant[1029:])


if __name__ == "__main__":
    try:
        result = run(Path(sys.argv[1]))
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error,
            AttributeError, np.linalg.LinAlgError) as exc:
        # Never pass CSV content or file paths through to the terminal.
        reason = str(exc) if isinstance(exc, InvalidInput) else type(exc).__name__
        raise SystemExit("Stopped before reporting scores: " + reason) from None
    print(json.dumps(result, indent=2, allow_nan=False))
