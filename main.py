import os
import sys
from datetime import date

import requests

import history
from email_sender import send_digest
from filter_agent import rank_articles, split_top_and_also
from scraper import get_all_articles
from summarizer import add_summaries

HEALTHCHECK_URL = os.getenv("HEALTHCHECK_URL")
CHUNK_SIZE = 45  # articles per prompt, to stay inside Groq's free per-minute limit


def ping_healthcheck():
    if not HEALTHCHECK_URL:
        print("⚠ HEALTHCHECK_URL not set, skipping ping")
        return
    try:
        response = requests.get(HEALTHCHECK_URL, timeout=10)
        print(f"✓ Healthcheck ping sent, status code: {response.status_code}")
    except Exception as e:
        print(f"✗ Healthcheck ping failed: {e}")


def summarize_and_send(ranked, kind):
    if not ranked:
        raise RuntimeError("No articles were picked, so no email was sent.")
    top_count = min(5, len(ranked))
    top, also = split_top_and_also(ranked)
    print("[3/4] Summarizing...")
    stories = add_summaries(top + also)
    print("[4/4] Sending email...")
    send_digest(stories[:top_count], stories[top_count:], kind)
    return stories


def run_daily():
    print("🤖 TRACE daily digest\n\n[1/4] Scraping...")
    past = history.load()
    scraped = get_all_articles()
    already_sent = history.sent_urls(past)
    fresh = [a for a in scraped if a["url"] not in already_sent]
    print(f"  → {len(scraped)} articles, {len(fresh)} not emailed before\n[2/4] Ranking...")

    stories = summarize_and_send(rank_articles(fresh, 10), "daily")
    history.save(past, scraped, stories)
    ping_healthcheck()


def run_weekly():
    """Sunday recap: the week's biggest stories, whether or not they were emailed."""
    print("🤖 TRACE weekly recap\n\n[1/4] Collecting the week...")
    past = history.load()
    scraped = get_all_articles(max_age_hours=7 * 24)

    week = {a["url"]: a for a in scraped}
    for entry in history.last_week(past):
        week[entry["url"]] = entry
    week = list(week.values())
    print(f"  → {len(week)} articles, {sum(bool(a.get('sent')) for a in week)} already emailed\n[2/4] Ranking...")

    # A full week is too big for one prompt: shortlist it in chunks, then rank the finalists.
    finalists = []
    for start in range(0, len(week), CHUNK_SIZE):
        finalists += rank_articles(week[start:start + CHUNK_SIZE], 5, "this week")
    ranked = rank_articles(finalists, 10, "this week")
    for a in ranked:
        a["covered_on"] = f"{date.fromisoformat(a['date']):%A}" if a.get("sent") else None

    stories = summarize_and_send(ranked, "weekly")
    history.save(past, scraped, stories)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "daily"
    if mode not in ("daily", "weekly"):
        sys.exit("Usage: python main.py [daily|weekly]")
    run_weekly() if mode == "weekly" else run_daily()
    print("\n✓ TRACE run complete.")
