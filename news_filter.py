"""news_filter.py — what the news leaves out: programme blurbs (TV, radio, podcasts) and everything published before today.
Used by scripts/fetch_news.py (never stored) and boxes/box_03_news.py (never shown, whatever the base still holds)."""
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from config import NEWS_DAY_ZONE, NEWS_EXCLUDE_PATTERNS

_EXCLUDE = [re.compile(p, re.I | re.M) for p in NEWS_EXCLUDE_PATTERNS]


def is_programme_blurb(titre: str, resume: str) -> bool:
    text = (titre or "") + "\n" + (resume or "")
    return any(p.search(text) for p in _EXCLUDE)


def today_from(now: datetime | None = None) -> str:
    """The last midnight of NEWS_DAY_ZONE, in universal time, written as the dates of the base."""
    day = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(NEWS_DAY_ZONE)).replace(hour=0, minute=0, second=0, microsecond=0)
    return day.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
