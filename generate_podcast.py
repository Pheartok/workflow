import os
import json
import asyncio
import smtplib
from email.message import EmailMessage
from datetime import datetime

import feedparser
from google import genai
from google.genai import types
import edge_tts
from pydub import AudioSegment


# ============================================================
# 1. FETCH WEEKLY TECHNOLOGY AND ECONOMICS NEWS
# ============================================================

RSS_FEEDS = [
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://www.theverge.com/rss/index.xml",
    "https://www.cnbc.com/id/10001147/device/rss/rss.html"
]


def get_weekly_headlines():
    articles = []

    for url in RSS_FEEDS:
        print(f"Checking news feed: {url}")

        feed = feedparser.parse(url)

        if not feed.entries:
            print(f"Warning: No articles found in {url}")
            continue

        for entry in feed.entries[:4]:
            title = entry.get("title", "Untitled Article")
            summary = entry.get("summary", "")[:250]

            articles.append(
                f"- {title}: {summary}"
            )

    if not articles:
        raise RuntimeError(
            "No news articles were retrieved from the RSS feeds."
        )

    print(f"Collected {len(articles)} news articles.")

    return "\n".join(articles)


# ============================================================
# 2. GENERATE PODCAST SCRIPT AND SPOTIFY DESCRIPTION
# ============================================================

def generate_content(news_summary):

    print("Generating podcast content with Gemini...")

    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"]
    )

    prompt = f"""
You are the producer for the podcast
'Warp & Wire: Worlds & Wonders'.

The podcast explores how technology, big business,
and economics influence one another.

Its focus includes:
- Technology companies
- Consumer economics
- Supply chains
- Digital ownership
- Business decisions
- Economic consequences of technological change

Here are recent technology and business news stories:

{news_summary}

YOUR TASK:

Choose the single most compelling economic theme
connecting 2-3 of these stories.

Write an engaging, conversational podcast episode
of approximately 900 words.

The episode features two hosts:

Alex = HostA
Maya = HostB

The discussion should feel like two
