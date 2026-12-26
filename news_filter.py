"""news_filter.py — what the news leaves out: programme blurbs (TV, radio, podcasts) everything published before today,
and any link that is not a plain https address (the headline stays, without a link).
Used by scripts/fetch_news.py (never stored) and boxes/box_03_news.py (never shown, whatever the base still holds)."""
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from config import NEWS_DAY_ZONE, NEWS_EXCLUDE_PATTERNS

_EXCLUDE = [re.compile(p, re.I | re.M) for p in NEWS_EXCLUDE_PATTERNS]


def is_programme_blurb(titre: str, resume: str) -> bool:
    text = (titre or "") + "\n" + (resume or "")
    return any(p.search(text) for p in _EXCLUDE)


def safe_link(link: str | None) -> str:
    """The link as given when it is a plain https address of a named site, else nothing."""
    link = (link or "").strip()
    try:
        u = urlsplit(link)
        plain = u.scheme == "https" and "@" not in u.netloc and re.fullmatch(r"(?:[\w-]+\.)+[^\W\d][\w-]+", u.hostname or "")
    except ValueError:
        return ""
    return link if plain and not re.search(r"[\s\\<>\"'\x00-\x1f]", link) else ""


def today_from(now: datetime | None = None) -> str:
    """The last midnight of NEWS_DAY_ZONE, in universal time, written as the dates of the base."""
    day = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(NEWS_DAY_ZONE)).replace(hour=0, minute=0, second=0, microsecond=0)
    return day.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
