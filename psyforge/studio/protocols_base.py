def utterance(choice, options):
    """Separate the coded intention from the surface wording."""
    if isinstance(choice, int):
        return choice, options[choice], "Сценарий"
    return choice


