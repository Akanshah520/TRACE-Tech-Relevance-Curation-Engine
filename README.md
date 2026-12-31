<div align="center">

# 🎯 TRACE
### Tech Relevance & Curation Engine

*A fully automated pipeline that collects, ranks, and summarizes daily tech news — delivered to your inbox every morning, for $0/month.*



</div>

---

## 📌 The Problem

Tech news moves faster than anyone can read. Most curation is either heavily paid, algorithmically optimized for clicks rather than substance, or just a firehose of headlines with no filter for what actually matters.

**TRACE** answers a narrower, more useful question every morning: *of everything published today, what would actually change how you build, hire, or think about the industry?*

---

## ⚙️ How It Works

```
SCRAPE            →  RANK               →  SUMMARIZE          →  DELIVER
12 sources,          LLM picks the best    Two lines each,       HTML email: top 5,
last 36 hours,       10 and scores them    from the article's    plus up to 5 more
already-sent         on 3 impact axes      feed description      worth a look
stories removed
```

**Every morning:** the top 5 stories, then up to 5 more that were relevant but missed the cut. A story is never emailed on two different mornings.

**Sunday evening:** a second email recaps the biggest stories of the week. Each is marked with the day it was emailed, or "New to you" if the daily mails missed it.

Triggered by **GitHub Actions cron jobs**, it runs entirely on GitHub's infrastructure. No server, no local machine, no manual step. It just shows up.

---

## ✨ Features

- 🔍 **12 sources**: industry news (Hacker News, TechCrunch, The Verge, Ars Technica, MIT Technology Review), AI labs (OpenAI, Google DeepMind, Hugging Face), engineering (InfoQ, GitHub Blog, Simon Willison) and research (arXiv AI)
- 🧩 **One broken source never stops the run**: it is skipped and logged
- 🧠 **LLM ranking on three axes**: each pick is scored 1–10 on **architecture**, **market** and **job** impact
- 🔗 **Links come from the source, never the LLM**: the model only returns article numbers, so it can't invent a URL
- ✍️ **Two-line summaries** written from the feed's own description, under a clickable title
- 🗓️ **Sunday recap** built from a rolling 10-day history
- 👥 **Configurable delivery**: toggle between single-recipient and multi-recipient delivery via one environment variable
- ⏰ **Fully unattended automation**: GitHub Actions cron, daily, zero manual triggering required
- 💰 **$0/month**: built entirely on free-tier infrastructure (Groq's free API tier + GitHub Actions' free CI/CD minutes)

---

## 🛠️ Tech Stack

| Layer | Technology | Why This Choice |
|---|---|---|
| Scraping | `requests`, `BeautifulSoup`, `feedparser` | HTML scraping for Hacker News; RSS for the other 11 — more stable than scraping raw HTML wherever a feed is available |
| Filtering & Summarization | Groq API (`openai/gpt-oss-120b`, low reasoning effort) | Fast, free-tier inference. Ranking and summarizing don't need long reasoning, so effort is set to low |
| Email | Gmail SMTP (`smtplib`) | No third-party email service dependency; secured via app-specific passwords |
| Scheduling | GitHub Actions (`cron`) | Free tier, no server to maintain, runs whether or not any machine of mine is on |
| Secrets | GitHub Encrypted Secrets / local `.env` | Credentials never touch source control, verified via `.gitignore` |

---

## 📂 Project Structure

```
tech_news_agent/
├── .github/
│   └── workflows/
│       └── daily_trace.yml      # Cron schedule + CI/CD pipeline definition
├── scraper.py                    # Stage 1: collects recent articles (add a source in one line)
├── filter_agent.py               # Stage 2: LLM ranks and scores the best 10
├── summarizer.py                 # Stage 3: two-line summary per article
├── email_sender.py               # Stage 4: builds & sends the email
├── llm.py                        # Groq calls, with retries for rate limits
├── history.py                    # Remembers recent articles in data/history.json
├── main.py                       # Runs the daily digest or the weekly recap
├── tests/                        # Offline tests
├── requirements.txt               # Locked dependency versions
└── .gitignore                     # Excludes .env and venv/ from version control
```

Run the tests with `python -m unittest discover tests`. They need no API key and send no email.

---

## 🚀 Running It Yourself

### 1. Clone & set up the environment

```bash
git clone https://github.com/Akanshah520/TRACE-Tech-Relevance-Curation-Engine.git
cd TRACE-Tech-Relevance-Curation-Engine

python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
```

### 2. Configure credentials

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
SENDER_EMAIL=your_gmail_address
GMAIL_APP_PASSWORD=your_16_char_app_password
RECIPIENT_EMAIL=recipient1@example.com,recipient2@example.com
MULTI_RECIPIENT_MODE=true
```

> **Note:** `GMAIL_APP_PASSWORD` requires 2-Step Verification enabled on your Google account — generate one at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords). Set `MULTI_RECIPIENT_MODE=false` to send only to the first address in `RECIPIENT_EMAIL`.

### 3. Run the full pipeline

```bash
python main.py          # daily digest
python main.py weekly   # Sunday recap
```

### 4. Automate it

Add the same values as **Repository Secrets** under `Settings → Secrets and variables → Actions` — see `.github/workflows/daily_trace.yml` for the exact schedule and configuration.

---

## 🧭 Design Decisions & Trade-offs

A project is more than its code, here's the reasoning behind the choices that shaped this one.

**Why not just use the biggest/most capable model available?**
Ranking and summarizing are structured tasks, not open-ended reasoning. TRACE first moved to `llama-3.3-70b` for speed. When Groq deprecated it, TRACE switched to `gpt-oss-120b`, which can reason, so its reasoning effort is set to low.

**Why migrate inference providers mid-build?**
The original provider's free tier carried a very small monthly credit ceiling, discovered only once real usage patterns were tested — not a hypothetical concern, an actual constraint hit during development. Migrating to a provider with a more generous, request-based free tier solved this without introducing any cost.

**Why RSS feeds over raw HTML scraping wherever possible?**
Raw HTML scraping breaks silently whenever a site redesigns its markup. RSS feeds are structured and meant for exactly this kind of automated consumption — more maintenance-resilient for sources that offer them.

**Why three independent impact scores instead of one relevance score?**
A single "relevance" number collapses distinct signals into one — something can be architecturally significant without being a hiring-market story, or vice versa. Scoring architecture, market, and job impact separately preserves that nuance and makes the *reasoning* behind each pick auditable, not just the ranking.

---

## 🐛 What Went Wrong (And What It Taught)

Real projects break in real ways — a few of the more instructive ones from building this:

- **A third-party API was deprecated mid-development.** The original inference endpoint stopped resolving entirely partway through the build — not a code bug, an entire hosting architecture change on the provider's side. Diagnosed via direct DNS failure investigation rather than assumption, and rebuilt against the new endpoint structure.
- **A reasoning model silently over-engineered a simple task.** Using a large chain-of-thought model for article ranking caused consistent request timeouts — the model was "thinking" through a task that didn't need deep reasoning. Swapping to a lighter, purpose-fit model resolved it in one change.
- **Credentials with invisible whitespace caused two separate authentication failures**, in two different systems (SMTP and an API header), diagnosed both times by isolating the exact byte-length of the loaded value rather than guessing at the cause.

---

## 📊 By the Numbers

| Metric | Value |
|---|---|
| Sources aggregated | 12 |
| Articles surfaced per digest | 5, plus up to 5 more |
| Emails | 1 every morning, 1 recap on Sunday evening |
| Monthly infrastructure cost | $0 |
| Manual steps required after deployment | 0 |

---

## 🗺️ Roadmap

- [ ] Lightweight faithfulness/verification pass on generated summaries
- [ ] Quantitative quality metrics tracked per run (filter ratio, source diversity, summary consistency)

---

<div align="center">

**Built, broken, debugged, and shipped — one deliberate decision at a time.**

</div>
