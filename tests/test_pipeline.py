"""Offline tests: no real feeds, Groq calls or emails. Run: python -m unittest discover tests"""
import sys
import tempfile
import time
import unittest
from datetime import timedelta
from email.utils import formatdate
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import email_sender
import filter_agent
import history
import llm
import main
import scraper
import summarizer


def article(n, **extra):
    return {"source": f"S{n % 4}", "title": f"Title {n}", "url": f"https://example.com/{n}",
            "description": f"Description {n}", **extra}


def scored(n, score=8, **extra):
    return article(n, architecture_impact=score, market_impact=score, job_impact=score, **extra)


class Reply:
    def __init__(self, content=b"", status=200, headers=None, body=None):
        self.content, self.status_code, self.headers = content, status, headers or {}
        self.text, self.body = str(body), body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


class ScraperTests(unittest.TestCase):
    def feed(self):
        def item(name, age_hours):
            return (f"<item><title>{name}</title><link>https://example.com/{name}</link>"
                    f"<description>&lt;p&gt;Hello &lt;b&gt;you&lt;/b&gt;&lt;/p&gt;</description>"
                    f"<pubDate>{formatdate(time.time() - age_hours * 3600)}</pubDate></item>")
        return f"<rss version='2.0'><channel>{item('new', 2)}{item('old', 100)}</channel></rss>".encode()

    def test_old_items_dropped_and_html_cleaned(self):
        with mock.patch("requests.get", return_value=Reply(self.feed())):
            found = scraper.scrape_feed("X", "https://x", 10, 36)
            self.assertEqual([a["title"] for a in found], ["new"])
            self.assertEqual(found[0]["description"], "Hello you")
            self.assertEqual(len(scraper.scrape_feed("X", "https://x", 10, 168)), 2)

    def test_one_dead_source_does_not_stop_the_rest(self):
        def get(url, **_):
            if "ycombinator" in url or "openai" in url:
                raise ConnectionError("down")
            return Reply(self.feed())
        with mock.patch("requests.get", get):
            self.assertEqual(len(scraper.get_all_articles()), 1)  # same link everywhere: deduped


class RankingTests(unittest.TestCase):
    def test_links_come_from_scraper_and_bad_ids_are_ignored(self):
        picks = {"picks": [{"id": 2, "architecture": 99, "url": "https://fake"}, {"id": 2}, {"id": 500}, "junk"]}
        with mock.patch("filter_agent.ask_json", return_value=picks):
            ranked = filter_agent.rank_articles([article(1), article(2)], 10)
        self.assertEqual([a["url"] for a in ranked], ["https://example.com/2"])
        self.assertEqual(ranked[0]["architecture_impact"], 10)

    def test_weak_stories_do_not_fill_the_second_section(self):
        ranked = [scored(n) for n in range(6)] + [scored(n, 3) for n in range(6, 10)]
        top, also = filter_agent.split_top_and_also(ranked)
        self.assertEqual((len(top), len(also)), (5, 1))

    def test_prompt_budget_keeps_every_source(self):
        many = [article(n, title="x" * 160, description="y" * 600) for n in range(400)]
        picked = filter_agent.fit_to_budget(many)
        self.assertLess(len(picked), 100)
        self.assertEqual(len({a["source"] for a in picked}), 4)


class LLMTests(unittest.TestCase):
    def test_waits_and_retries_on_rate_limit(self):
        ok = Reply(body={"choices": [{"message": {"content": '{"a": 1}'}}]})
        with mock.patch("requests.post", side_effect=[Reply(status=429, headers={"retry-after": "7"}), ok]), \
                mock.patch("time.sleep") as sleep:
            self.assertEqual(llm.ask_json("hi"), {"a": 1})
        sleep.assert_called_once_with(8.0)

    def test_summary_falls_back_to_description(self):
        with mock.patch("summarizer.ask_json", side_effect=RuntimeError("down")):
            self.assertEqual(summarizer.add_summaries([article(1)])[0]["summary"], "Description 1")


class EmailTests(unittest.TestCase):
    def test_titles_are_links_shown_once_and_escaped(self):
        html = email_sender.format_email_body(
            [scored(1, summary="S1", title="A <b> story")], [scored(2, summary="S2")])
        self.assertIn('<a href="https://example.com/1"', html)
        self.assertIn('<a href="https://example.com/2"', html)
        self.assertEqual(html.count("A &lt;b&gt; story"), 1)
        self.assertIn("Also worth a look", html)

    def test_empty_second_section_is_hidden(self):
        self.assertNotIn("Also worth a look", email_sender.format_email_body([scored(1, summary="s")], []))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (
            mock.patch("history.HISTORY_FILE", Path(folder.name) / "data" / "history.json"),
            mock.patch("main.add_summaries", lambda s: [{**a, "summary": "s"} for a in s]),
            mock.patch("main.ping_healthcheck"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.sent = []
        patch = mock.patch("main.send_digest", lambda top, also, kind: self.sent.append((top, also, kind)))
        patch.start()
        self.addCleanup(patch.stop)

    def rank(self, articles, count, period="today"):
        return [{**a, "architecture_impact": 8, "market_impact": 8, "job_impact": 8} for a in articles[:count]]

    def test_second_day_does_not_repeat_and_recap_labels_stories(self):
        with mock.patch("main.rank_articles", self.rank), \
                mock.patch("main.get_all_articles", lambda **_: [article(n) for n in range(15)]):
            main.run_daily()
            main.run_daily()
            day1, day2 = ({a["url"] for a in top + also} for top, also, _ in self.sent)
            self.assertEqual((len(day1), len(day2)), (10, 5))
            self.assertFalse(day1 & day2)
            with mock.patch("main.get_all_articles", lambda **_: [article(99)]):
                main.run_weekly()
        top, also, kind = self.sent[-1]
        self.assertEqual(kind, "weekly")
        labels = {a["url"]: a["covered_on"] for a in top + also}
        self.assertIsNone(labels["https://example.com/99"])
        self.assertIn(f"{history.today():%A}", labels.values())

    def test_recap_works_with_no_history(self):
        with mock.patch("main.rank_articles", self.rank), \
                mock.patch("main.get_all_articles", lambda **_: [article(n) for n in range(130)]):
            main.run_weekly()
        self.assertIsNone(self.sent[0][0][0]["covered_on"])

    def test_nothing_picked_sends_nothing(self):
        with mock.patch("main.rank_articles", return_value=[]), \
                mock.patch("main.get_all_articles", return_value=[]):
            with self.assertRaises(RuntimeError):
                main.run_daily()
        self.assertEqual(self.sent, [])

    def test_history_forgets_old_entries(self):
        old = {**article(1), "date": (history.today() - timedelta(days=30)).isoformat(), "sent": True}
        history.save([old], [article(2)], [])
        self.assertEqual([e["title"] for e in history.load()], ["Title 2"])


if __name__ == "__main__":
    unittest.main()
