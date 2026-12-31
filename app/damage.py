"""The damage questions. Each answer decides which answers may come next."""

TREE = {
    "property": {
        "building": {
            "water": {"roof": {}, "window": {}, "pipe": {}, "unknown": {}},
            "fire": {},
            "storm": {},
        },
        "contents": {
            "water": {"pipe": {}, "unknown": {}},
            "theft": {},
        },
    },
    "vehicle": {
        "own_vehicle": {"collision": {}, "theft": {}},
    },
}


def next_options(*chosen: str) -> list[str]:
    """The answers allowed after the ones already chosen."""
    options = TREE
    for answer in chosen:
        options = options[answer]
    return list(options)


def is_complete(path: list[str]) -> bool:
    """True when every answer is allowed and no question is left open."""
    try:
        return next_options(*path) == []
    except KeyError:
        return False