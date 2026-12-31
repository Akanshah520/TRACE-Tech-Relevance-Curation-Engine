import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape

from dotenv import load_dotenv

import history

load_dotenv()

SENDER_EMAIL = os.getenv("SENDER_EMAIL")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")

# "true" sends to every address in RECIPIENT_EMAIL (comma-separated).
# Anything else sends to just the first address.
MULTI_RECIPIENT_MODE = os.getenv("MULTI_RECIPIENT_MODE", "false").strip().lower() == "true"
_all_recipients = [e.strip() for e in os.getenv("RECIPIENT_EMAIL", "").split(",") if e.strip()]
RECIPIENT_EMAILS = _all_recipients if MULTI_RECIPIENT_MODE else _all_recipients[:1]

TEXT = {
    "daily": {
        "subject": "📰 Daily Tech News",
        "greeting": "Good morning Rei☀️ Here's what mattered in tech today.",
        "top": "Top 5",
    },
    "weekly": {
        "subject": "🗞️ Your Week in Tech",
        "greeting": "Good evening Rei🌙 Here's the week in tech, including what the daily mails missed.",
        "top": "Biggest stories of the week",
    },
}


def _badge(label, score):
    color = "#c0392b" if score >= 8 else "#b9770e" if score >= 6 else "#6c7a7b"
    return (f'<span style="display:inline-block; color:{color}; font-size:11px; '
            f'font-weight:600; margin-right:12px;">{label} {score}/10</span>')


def _title_link(a, size):
    return (f'<a href="{escape(a["url"], quote=True)}" style="color:#1a4fa3; text-decoration:underline; '
            f'font-size:{size}px; font-weight:600; line-height:1.4;">{escape(a["title"])}</a>')


def _source_line(a, kind):
    line = escape(a["source"])
    if kind == "weekly":
        line += f" · In {a['covered_on']}'s mail" if a.get("covered_on") else " · 🆕 New to you"
    return f'<div style="margin-top:4px; font-size:12px; color:#777;">{line}</div>'


def _summary(a):
    return (f'<div style="margin-top:6px; font-size:14px; color:#333; line-height:1.5;">'
            f'{escape(a.get("summary", ""))}</div>')


def _heading(text):
    return (f'<div style="font-size:13px; font-weight:700; color:#777; text-transform:uppercase; '
            f'letter-spacing:0.5px; margin:0 0 14px 0;">{text}</div>')


def format_email_body(top, also, kind="daily"):
    text = TEXT[kind]
    top_html = "".join(f"""
        <div style="border:1px solid #e8e8e8; border-radius:10px; padding:16px 18px; margin-bottom:14px;">
            {_title_link(a, 16)}
            {_source_line(a, kind)}
            {_summary(a)}
            <div style="margin-top:10px;">
                {_badge("Architecture", a["architecture_impact"])}{_badge("Market", a["market_impact"])}{_badge("Job", a["job_impact"])}
            </div>
        </div>""" for a in top)

    also_html = ""
    if also:
        also_html = '<div style="height:14px;"></div>' + _heading("Also worth a look") + "".join(f"""
        <div style="border-top:1px solid #eee; padding:12px 0;">
            {_title_link(a, 14)}
            {_source_line(a, kind)}
            {_summary(a)}
        </div>""" for a in also)

    return f"""<html>
<body style="font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif; background:#f4f5f7; margin:0; padding:24px 12px;">
    <div style="max-width:600px; margin:0 auto; background:#ffffff; border-radius:16px; overflow:hidden;">
        <div style="background:#1a1a2e; padding:28px;">
            <div style="font-size:22px; font-weight:700; color:#ffffff;">🎯 TRACE</div>
            <div style="font-size:13px; color:#b8b8cc; margin-top:4px;">{history.today():%B %d, %Y}</div>
        </div>
        <div style="padding:28px;">
            <p style="font-size:15px; color:#333; margin:0 0 22px 0;">{text["greeting"]}</p>
            {_heading(text["top"])}
            {top_html}
            {also_html}
        </div>
        <div style="padding:20px 28px; background:#fafafa; border-top:1px solid #eee; text-align:center; font-size:12px; color:#777;">
            Curated automatically by TRACE • Scrape → Rank → Summarize → Deliver
        </div>
    </div>
</body>
</html>"""


def send_digest(top, also, kind="daily"):
    if not RECIPIENT_EMAILS:
        raise RuntimeError("RECIPIENT_EMAIL is not set.")
    body = format_email_body(top, also, kind)

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
        server.starttls()
        server.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
        # One message each, so readers don't see each other's addresses.
        for recipient in RECIPIENT_EMAILS:
            message = MIMEMultipart("alternative")
            message["Subject"] = f"{TEXT[kind]['subject']} - {history.today():%b %d, %Y}"
            message["From"] = SENDER_EMAIL
            message["To"] = recipient
            message.attach(MIMEText(body, "html", "utf-8"))
            server.sendmail(SENDER_EMAIL, [recipient], message.as_string())

    print(f"✓ Email sent to {len(RECIPIENT_EMAILS)} recipient(s)")
