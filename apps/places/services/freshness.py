"""Vigencia (RN-05) y puntaje de información disponible (PLAN D-22)."""

from datetime import date

STALE_AFTER_DAYS = 730  # 24 meses
LIFECYCLE_PREFIXES = ("disused:", "abandoned:", "was:", "demolished:", "removed:")
LIFECYCLE_FLAGS = ("disused", "abandoned", "demolished")


def is_closed(tags):
    if any(key.startswith(LIFECYCLE_PREFIXES) for key in tags):
        return True
    if any(tags.get(flag) == "yes" for flag in LIFECYCLE_FLAGS):
        return True
    return tags.get("opening_hours", "").strip().lower() in {"closed", "off"}


def parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def last_check(tags, edited_at, today):
    """Fecha de verificación declarada; si no hay, la última edición en OSM."""
    for key in ("check_date", "survey:date"):
        found = parse_date(tags.get(key, ""))
        if found and found <= today:
            return found
    return parse_date(edited_at)


def freshness(checked, today):
    if checked is None or (today - checked).days > STALE_AFTER_DAYS:
        return "verify"
    return "current"


def score(tags, checked, today):
    def has(*keys):
        return any(tags.get(key) for key in keys)

    points = 0
    points += 25 if has("phone", "website", "contact:phone", "contact:website") else 0
    points += 15 if has("opening_hours") else 0
    points += 10 if has("addr:street", "addr:full", "addr:place") else 0
    points += 20 if has("description", "description:es", "wikipedia", "wikidata") else 0
    points += 30 if freshness(checked, today) == "current" else 0
    return points
