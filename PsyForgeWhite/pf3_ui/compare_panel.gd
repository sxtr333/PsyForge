extends RefCounted
## Draw helpers for PF3 compare mode (family episodes).

static func first_decision_diff(ep: Dictionary) -> int:
    var days = ep.get("days", [])
    for i in range(days.size()):
        var d = days[i]
        if d.get("A", {}) != d.get("B", {}):
            return i
    return -1

static func first_outcome_diff(ep: Dictionary) -> int:
    var days = ep.get("days", [])
    for i in range(days.size()):
        var d = days[i]
        if d.get("A", {}).get("ok") != d.get("B", {}).get("ok"):
            return i
    return -1

static func day_label(ep: Dictionary, day_idx: int, branch: String) -> String:
    var days = ep.get("days", [])
    if day_idx < 0 or day_idx >= days.size():
        return ""
    var d = days[day_idx]
    var side = d.get(branch, {})
    return "%s · %s → %s" % [d.get("event", ""), side.get("choice", ""), side.get("outcome", "")]