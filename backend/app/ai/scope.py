"""Determine requested NFL seasons before selecting snapshots or calling a model."""
import re

_YEAR = r"(?:19|20)\d\d"
_EXPLICIT = re.compile(
    rf"\b({_YEAR})\b(?!\.\d)"
    rf"(?:\s*(?:[-–—]|to\b|through\b|thru\b|until\b)\s*({_YEAR}|\d\d)\b)?"
)
_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_WINDOW = re.compile(
    rf"\b(?:past|last|previous|prior|most recent)\s+(\d{{1,2}}|{'|'.join(_NUMBERS)})"
    r"\s+(?:(completed|full|finished)\s+)?(?:regular\s+)?(?:seasons?|years?)\b"
)
_ALL = re.compile(
    r"\b(?:all[- ]time|(?:all|every|each)(?: available| imported| \d+)? (?:seasons?|years?)|"
    r"league(?:'s)? history|historically|ever|since inception|across history)\b"
)
_FOLLOW = re.compile(
    r"^(?:and|what about|how about|now|instead|also|then|what if|why|explain|break (?:it|that)|"
    r"show (?:me )?(?:the (?:players|details|math|breakdown|evidence|scores)|their|those|that|a breakdown)|do (?:it|that|the same)|"
    r"include|exclude|only|without|with|sort|filter|compare them|i don'?t understand)\b"
    r"|\b(?:them|those|that (?:season|year|team|result)|same (?:season|year|question)|"
    r"those (?:years|seasons)|that calculation|they|did you|you get)\b"
)
_EXCLUDE = re.compile(
    rf"\b(?:except(?: for)?|excluding|exclude|but not|without|omit|skip|not)\s+(?:the\s+)?"
    rf"(?={_YEAR}\b|(?:last|this|current|previous) (?:season|year)\b)"
)


def _requested(text, years):
    latest = years[-1] if years else None
    found = set()
    for match in _EXPLICIT.finditer(text):
        start, end = match.groups()
        # A stat threshold such as "over 2024 points" is not a requested year.
        if (not end and re.match(r"\s*(?:points?|pts?|yards?|yds?|pf|pa)\b", text[match.end():])
                and re.search(r"(?:\b(?:scored|over|under|than|least|most|exactly|allowed)|[<>]=?)\s*$",
                              text[:match.start()])):
            continue
        first = int(start)
        last = int(start[:2] + end if end and len(end) == 2 else end or start)
        if latest is not None and not end and re.search(r"\bsince\s+$", text[:match.start()]):
            last = max(first, latest)
        found.update(range(min(first, last), max(first, last) + 1))
    for a, b in re.findall(rf"\bbetween\s+({_YEAR})\s+and\s+({_YEAR})\b", text):
        found.update(range(min(int(a), int(b)), max(int(a), int(b)) + 1))
    if latest is not None:
        if re.search(r"\b(?:this|current|latest|most recent) (?:regular )?(?:season|year)\b", text):
            found.add(latest)
        if re.search(r"\b(?:last|previous|prior) (?:regular )?(?:season|year)\b", text):
            found.add(latest - 1)
        for count, completed in _WINDOW.findall(text):
            n = int(count) if count.isdigit() else _NUMBERS.index(count)
            stop = latest if completed else latest + 1
            found.update(range(stop - n, stop))
    if found:
        return found
    if _ALL.search(text):
        return set(years)
    return None


def _prior(previous, years):
    for item in reversed(previous or []):
        if isinstance(item, dict):
            saved = item.get("years")
            if saved == "all":
                return set(years)
            if isinstance(saved, (list, tuple)):
                values = {int(y) for y in saved if re.fullmatch(_YEAR, str(y))}
                if values:
                    return values
            item = item.get("question")
        if isinstance(item, str) and item.strip():
            scoped = resolve_scope(item, [], years)
            if scoped is not None:
                return set(scoped)
            if not _FOLLOW.search(item.strip().lower()):
                break
    return None


def resolve_scope(question, previous, available) -> list[int] | None:
    """Return sorted requested years, including unavailable ones. None leaves scope unspecified.

    Relative dates are anchored to the newest import. Preserve calendar gaps so the
    caller can report missing seasons instead of silently substituting other data.
    """
    years = sorted({int(y["year"] if isinstance(y, dict) else y) for y in available})
    text = " ".join(question.lower().replace("’", "'").split())
    base, *exclusions = _EXCLUDE.split(text)
    selected = _requested(base, years)
    if selected is None and (_FOLLOW.search(text) or exclusions):
        selected = _prior(previous, years)
    if selected is None and exclusions:
        selected = set(years)
    if selected is None:
        return None
    for clause in exclusions:
        selected.difference_update(_requested(clause, years) or ())
    return sorted(selected)
