"""Remembers recent articles, so daily mails don't repeat and Sunday can look back."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HISTORY_FILE = Path(__file__).parent / "data" / "history.json"
IST = timezone(timedelta(hours=5, minutes=30))
KEEP_DAYS = 10


def today():
    return datetime.now(IST).date()


def load():
    if not HISTORY_FILE.exists():
        return []
    return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))


def sent_urls(entries):
    return {e["url"] for e in entries if e["sent"]}


def last_week(entries):
    start = today() - timedelta(days=7)
    return [e for e in entries if date.fromisoformat(e["date"]) > start]


def save(entries, scraped, sent):
    """Add this run's articles. A story keeps the date it was first emailed."""
    by_url = {e["url"]: e for e in entries}
    sent_now = {a["url"] for a in sent}
    for a in [*scraped, *sent]:
        old = by_url.get(a["url"])
        if old and (old["sent"] or a["url"] not in sent_now):
            continue
        by_url[a["url"]] = {
            "date": today().isoformat(),
            "source": a["source"],
            "title": a["title"],
            "url": a["url"],
            "description": a.get("description", "")[:300],
            "sent": a["url"] in sent_now,
        }

    oldest = today() - timedelta(days=KEEP_DAYS)
    kept = [e for e in by_url.values() if date.fromisoformat(e["date"]) >= oldest]
    HISTORY_FILE.parent.mkdir(exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
