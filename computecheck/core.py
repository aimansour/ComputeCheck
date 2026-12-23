"""Decisions deliberately know nothing about project names or revisions."""


def assess(expected: int, measurements: list[int], repeats: int) -> str:
    """Compare a positive count only when every repetition agrees."""
    if any(type(n) is not int or n <= 0 for n in (expected, repeats, *measurements)):
        return "inconclusive"
    if len(measurements) != repeats or len(set(measurements)) != 1:
        return "inconclusive"
    return "match" if measurements[0] == expected else "mismatch"
