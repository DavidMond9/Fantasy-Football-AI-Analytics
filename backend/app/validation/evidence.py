"""Check numerical agreement with retrieved cells. This cannot prove query semantics."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


_NUMBER = re.compile(
    r"(?<![\w.#])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?!\w)(\s*%)?"
)
_LABEL = re.compile(r"\b(?:team|player|manager|name|names|opponent|alias|roster|owner|id)\b", re.I)
_LIMITED = re.compile(r"\b(?:partial|incomplete|truncated|missing data|coverage gaps?|unavailable)\b", re.I)
_ESTIMATE = re.compile(r"\b(?:estimat\w+|projected|projections?|hypothetical|simulat\w+|would have|modeled)\b", re.I)


def _number(value):
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        n = Decimal(str(value))
        if not n.is_finite():
            raise ValueError
        return n
    return None


def _cells(tables):
    numbers, labels = set(), set()
    for table in tables:
        for row in table["rows"]:
            for header, value in zip(table["columns"], row, strict=True):
                if value is None:
                    continue
                key = header.replace("_", " ").lower()
                numeric = _number(value)
                if key.endswith(" id") or key in ("id", "year", "season"):
                    continue
                if numeric is not None:
                    numbers.add(numeric)
                elif isinstance(value, str) and any(c.isdigit() for c in value):
                    if _LABEL.search(key) and not re.search(r"points|score|total|count", key):
                        labels.add(value)
                    else:
                        # Formatted record, percentage, score or other composite cell.
                        for match in _NUMBER.finditer(value.replace("−", "-")):
                            numbers.add(Decimal(match[1].replace(",", "")))
    return numbers, labels


def _matches(amount, percentage, numbers):
    if amount in numbers:
        return True
    # Reports may round to fewer decimal places, or show a 0..1 share as a percent.
    for n in numbers:
        values = (n, n * 100) if percentage and abs(n) <= 1 else (n,)
        for value in values:
            if value == amount:
                return True
            if abs(value - amount) < 1 and value.quantize(amount, rounding=ROUND_HALF_UP) == amount:
                return True
    return False


def _claims(text, labels):
    text = text.replace("−", "-")
    for name in sorted(labels, key=len, reverse=True):
        if name.lower() in text.lower():
            text = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", text, flags=re.I)
    text = re.sub(r"\[\d+\]|\b(?:19|20)\d\d\s*[-–]\s*\d\d\b", " ", text)
    for match in _NUMBER.finditer(text):
        raw = match[1].replace(",", "")
        if re.fullmatch(r"(19|20)\d\d", raw) and not re.match(
                r"\s*(?:points?|pts?|yards?|yds?|pf|pa)\b", text[match.end():], re.I):
            continue
        if re.search(r"\b(?:top|bottom|round|pick|no\.|ranked?)\s*$", text[:match.start()], re.I):
            continue
        yield Decimal(raw), bool(match[2])


_SUBJECT = {"team", "team name", "player", "player name", "manager", "manager name"}
_POINTS = {"points", "pts", "pf", "fantasy points", "points for", "total points", "score"}
_SCORE_CLAIM = re.compile(
    r"\s+(?:scored|put up|posted|recorded)\s+" + _NUMBER.pattern + r"\s+(?:fantasy\s+)?(?:points?|pts?)\b",
    re.I,
)


def _misattributed_score(summary, tables):
    """Check explicit 'Name scored N points' claims where rows have an unambiguous score."""
    scores = {}
    for table in tables:
        columns = [key.replace("_", " ").strip().lower() for key in table["columns"]]
        metrics = [i for i, key in enumerate(columns) if key in _POINTS]
        subjects = [i for i, key in enumerate(columns) if key in _SUBJECT]
        if len(metrics) != 1 or len(subjects) != 1:
            continue
        for row in table["rows"]:
            name, amount = row[subjects[0]], _number(row[metrics[0]])
            if isinstance(name, str) and name.strip() and amount is not None:
                scores.setdefault(name.strip().lower(), set()).add(amount)

    text = summary.lower().replace("**", "").replace("−", "-")
    names = sorted(scores, key=len, reverse=True)
    for claim in _SCORE_CLAIM.finditer(text):
        prefix = text[:claim.start()]
        for name in names:
            if not prefix.endswith(name):
                continue
            before = prefix[:-len(name)]
            if before and (before[-1].isalnum() or before[-1] == "_"):
                continue
            if re.search(r"(?:\band|\bor|&)\s+$", before):
                break
            if not _matches(Decimal(claim[1].replace(",", "")), False, scores[name]):
                return True
            break
    return False


def _check(result):
    tables = {}
    for item in result.get("evidence", []):
        key = item["id"]
        if type(key) is not int or key <= 0 or key in tables:
            return "failed", "The supporting tables could not be matched."
        tables[key] = item
    if not any(item["rows"] for item in tables.values()):
        return "insufficient", "No matching results were available to check."
    display = result.get("display")
    if display is not None and (type(display) is not int or display < 0):
        return "failed", "The main table could not be matched."
    main = tables.get(display)
    if display and (not main or not main["rows"]):
        return "failed", "The main table has no matching results."

    incomplete = bool(main and main.get("truncated"))
    seen = {display}
    texts = [result.get(k) or "" for k in ("summary", "explanation", "caveats")]
    checked_sum = False
    for spec in result.get("support", []):
        key = spec["id"]
        detail = tables.get(key)
        if type(key) is not int or key in seen or not detail or not detail["rows"]:
            return "failed", "A breakdown could not be matched to its results."
        seen.add(key)
        texts.append(spec.get("title", ""))
        incomplete |= bool(detail.get("truncated"))
        part, total = spec.get("sum_column"), spec.get("total_column")
        if not part and not total:
            continue
        if (not main or not part or not total or main["columns"].count(total) != 1
                or detail["columns"].count(part) != 1):
            return "failed", "The breakdown and total use unmatched columns."
        if detail.get("truncated"):
            continue
        expected = _number(main["rows"][0][main["columns"].index(total)])
        idx = detail["columns"].index(part)
        amounts = [_number(row[idx]) for row in detail["rows"]]
        if expected is None or None in amounts:
            return "failed", "The breakdown needs a score for every contributor."
        if abs(sum(amounts) - expected) >= Decimal("0.005"):
            return "failed", "The contributions do not add up to the displayed total."
        checked_sum = True

    text = " ".join(texts)
    numbers, labels = _cells(tables.values())
    claims = list(_claims(text, labels))
    if any(not _matches(n, percent, numbers) for n, percent in claims):
        return "failed", "A reported number could not be matched to the results."
    if _misattributed_score(result.get("summary") or "", tables.values()):
        return "failed", "A named team or player score does not match its own results."
    if incomplete or any(t.get("truncated") for t in tables.values()) or _LIMITED.search(text):
        return "partial", "Some results or supporting details are incomplete."
    if _ESTIMATE.search(text):
        return "estimated", "This comparison uses estimates or assumptions."
    if checked_sum:
        return "verified", "The breakdown totals match the displayed figures."
    if not claims:
        return "partial", "The results contain no numerical claim to cross-check."
    return "verified", "Reported numbers match values in the retrieved results."


def check_evidence(result) -> tuple[str, str]:
    """Return a safe status and message without exposing query text, IDs or row data."""
    try:
        return _check(result)
    except (KeyError, IndexError, TypeError, ValueError, InvalidOperation, AttributeError):
        return "failed", "Some supporting details could not be checked."
