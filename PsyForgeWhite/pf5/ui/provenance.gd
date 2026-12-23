extends RefCounted
## Labels for catalog.baseline and family claims — no invented documentary facts.

const BADGES := ["DOCUMENTED", "INTERPRETATION", "SYNTHETIC", "OBSERVED", "UNKNOWN"]

const HINT := {
	"DOCUMENTED": "документ P-01",
	"INTERPRETATION": "интерпретация или оценка авторов",
	"SYNTHETIC": "авторская рабочая реконструкция на T0",
	"OBSERVED": "наблюдение авторов в публикации",
	"UNKNOWN": "граница сведений или неизвестно на T0",
}


static func badge(claim: Dictionary) -> String:
	var key := str(claim.get("provenance", claim.get("origin", "UNKNOWN")))
	if key not in BADGES:
		return "UNKNOWN"
	return key


static func headline(claim: Dictionary) -> String:
	var line := badge(claim) + "  ·  " + str(HINT.get(badge(claim), ""))
	if claim.has("period"):
		line += "  ·  " + str(claim.period)
	if str(claim.get("scope", "")) == "t0":
		line += "  ·  scope T0"
	elif str(claim.get("scope", "")) == "historical":
		line += "  ·  scope история"
	return line