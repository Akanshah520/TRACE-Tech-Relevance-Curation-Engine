"""One place for every Groq call, with retries for the free tier's per-minute limit."""
import json
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
API_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
MAX_TRIES = 5


def _wait_seconds(response, attempt):
    try:
        return min(float(response.headers.get("retry-after", "")) + 1, 90)
    except ValueError:
        return 20 * attempt


def ask_json(prompt, max_tokens=2500):
    """Send a prompt and return the reply as a dict. Raises if every try fails."""
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
        "reasoning_effort": "low",
        "max_completion_tokens": max_tokens,
    }
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
    problem = ""

    for attempt in range(1, MAX_TRIES + 1):
        wait = 5 * attempt
        try:
            response = requests.post(API_URL, headers=headers, json=payload, timeout=60)
            if response.status_code == 200:
                reply = json.loads(response.json()["choices"][0]["message"]["content"])
                if isinstance(reply, dict):
                    return reply
                problem = "reply was not a JSON object"
            else:
                problem = f"{response.status_code}: {response.text[:200]}"
                if response.status_code in (401, 403, 404, 413):
                    break  # trying again will not help
                if response.status_code == 429:
                    wait = _wait_seconds(response, attempt)
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as e:
            problem = f"{type(e).__name__}: {e}"

        if attempt < MAX_TRIES:
            print(f"  … Groq try {attempt} failed ({problem[:80]}), waiting {wait:.0f}s")
            time.sleep(wait)

    raise RuntimeError(f"Groq call failed: {problem}")
