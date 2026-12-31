import calendar
import re
import time

import feedparser
import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; TRACE news digest)"}

# To add a source, add one line here: (name, feed URL, most articles to take per run).
FEEDS = [
    # Industry news
    ("TechCrunch", "https://techcrunch.com/feed/", 8),
    ("The Verge", "https://www.theverge.com/rss/index.xml", 8),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", 8),
    ("MIT Technology Review", "https://www.technologyreview.com/topic/artificial-intelligence/feed", 4),
    # Straight from the AI labs
    ("OpenAI", "https://openai.com/news/rss.xml", 5),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml", 5),
    ("Hugging Face", "https://huggingface.co/blog/feed.xml", 5),
    # How engineers actually build things
    ("InfoQ", "https://feed.infoq.com/", 6),
    ("GitHub Blog", "https://github.blog/feed/", 4),
    ("Simon Willison", "https://simonwillison.net/atom/everything/", 4),
    # Research (this feed is empty on weekends)
    ("arXiv AI", "https://rss.arxiv.org/rss/cs.AI", 8),
]


def clean_text(html, limit=600):
    """Turn a feed's HTML description into short plain text."""
    text = BeautifulSoup(html or "", "html.parser").get_text(" ")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^arXiv:.*?Abstract:\s*", "", text)
    return text[:limit]


def scrape_feed(source, feed_url, limit, max_age_hours):
    response = requests.get(feed_url, headers=HEADERS, timeout=15)
    response.raise_for_status()
    cutoff = time.time() - max_age_hours * 3600

    articles = []
    for entry in feedparser.parse(response.content).entries:
        if entry.get("arxiv_announce_type", "new").startswith("replace"):
            continue  # an updated old paper, not news
        published = entry.get("published_parsed") or entry.get("updated_parsed")
        if published and calendar.timegm(published) < cutoff:
            continue
        if not entry.get("title") or not entry.get("link", "").startswith("http"):
            continue
        articles.append({
            "source": source,
            "title": clean_text(entry.title, 200),
            "url": entry.link,
            "description": clean_text(entry.get("summary", "")),
        })
        if len(articles) == limit:
            break
    return articles


def scrape_hacker_news(limit=15):
    response = requests.get("https://news.ycombinator.com", headers=HEADERS, timeout=15)
    response.raise_for_status()
    soup = BeautifulSoup(response.content, "html.parser")

    articles = []
    for row in soup.find_all("tr", class_="athing")[:limit]:
        link = row.select_one("span.titleline a")
        if link and link.get("href", "").startswith("http"):
            articles.append({
                "source": "Hacker News",
                "title": link.text,
                "url": link["href"],
                "description": "",  # the front page only has titles
            })
    return articles


def get_all_articles(max_age_hours=36):
    """Collect recent articles. One broken source never stops the others."""
    jobs = [("Hacker News", scrape_hacker_news)]
    for source, url, limit in FEEDS:
        jobs.append((source, lambda s=source, u=url, n=limit: scrape_feed(s, u, n, max_age_hours)))

    all_articles, seen = [], set()
    for source, job in jobs:
        try:
            found = job()
        except Exception as e:
            print(f"  ✗ {source}: skipped ({type(e).__name__}: {e})")
            continue
        print(f"  ✓ {source}: {len(found)}")
        for article in found:
            if article["url"] not in seen:
                seen.add(article["url"])
                all_articles.append(article)
    return all_articles


if __name__ == "__main__":
    articles = get_all_articles()
    print(f"\nFound {len(articles)} articles\n")
    for a in articles:
        print(f"[{a['source']}] {a['title'][:80]}")
