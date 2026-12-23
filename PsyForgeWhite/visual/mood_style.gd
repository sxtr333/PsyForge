extends RefCounted
## Цвета и подписи эмоций для HUD и кольца на полу.

const ORDER: Array[String] = [
    "ожидание",
    "тревога",
    "напряжение",
    "интерес",
    "удивление",
    "радость",
    "спокойствие",
]

const FG: Dictionary = {
    "ожидание": "4a5568",
    "тревога": "9b2c2c",
    "напряжение": "7c2d12",
    "интерес": "1e4f91",
    "удивление": "6b46c1",
    "радость": "1a6b4a",
    "спокойствие": "2d6a6b",
}

const BG: Dictionary = {
    "ожидание": "e8edf3",
    "тревога": "fde8e8",
    "напряжение": "ffedd5",
    "интерес": "dbeafe",
    "удивление": "ede9fe",
    "радость": "d1fae5",
    "спокойствие": "ccfbf1",
}

const RING: Dictionary = {
    "ожидание": "94a3b8",
    "тревога": "dc2626",
    "напряжение": "ea580c",
    "интерес": "2563eb",
    "удивление": "7c3aed",
    "радость": "059669",
    "спокойствие": "0d9488",
}

static func normalize(mood: String) -> String:
    if ORDER.has(mood):
        return mood
    return "ожидание"

static func fg(mood: String) -> String:
    return FG.get(normalize(mood), FG["ожидание"])

static func bg(mood: String) -> String:
    return BG.get(normalize(mood), BG["ожидание"])

static func ring(mood: String) -> String:
    return RING.get(normalize(mood), RING["ожидание"])