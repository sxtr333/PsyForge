extends RefCounted

const CRITERIA := ["action", "text", "frame"]


static func first_divergence(branches: Dictionary, arms: Array, criterion: String = "action") -> int:
	var crit := criterion if criterion in CRITERIA else "action"
	var ref_arm: String = arms[0] if arms.size() > 0 else "A"
	var ref: Array = branches.get(ref_arm, [])
	var n: int = ref.size()
	for i in range(n):
		for arm in arms:
			if arm == ref_arm:
				continue
			var other: Array = branches.get(arm, [])
			if i >= other.size():
				return i
			if _lines_differ(ref[i], other[i], crit):
				return i
	return -1


static func arms_agree_at(branches: Dictionary, arms: Array, step: int, criterion: String) -> bool:
	var ref_arm: String = arms[0] if arms.size() > 0 else "A"
	var ref: Array = branches.get(ref_arm, [])
	if step < 0 or step >= ref.size():
		return true
	for arm in arms:
		if arm == ref_arm:
			continue
		var other: Array = branches.get(arm, [])
		if step >= other.size():
			return false
		if _lines_differ(ref[step], other[step], criterion):
			return false
	return true


static func _lines_differ(a: Dictionary, b: Dictionary, criterion: String) -> bool:
	match criterion:
		"text":
			return str(a.get("line", "")) != str(b.get("line", ""))
		"frame":
			return a != b
		_:
			var aa = a.get("action", null)
			var bb = b.get("action", null)
			if aa is String and bb is String:
				return aa != bb
			return aa != bb