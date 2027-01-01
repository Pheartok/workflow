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

The discussion should feel like two knowledgeable
people exploring a subject together.

Avoid sounding like a formal news broadcast.

Keep the conversation natural, thoughtful,
analytical, and interesting.

Do not include stage directions such as:
[laughs]
[pauses]
*sighs*

These would be spoken aloud by the text-to-speech system.

Also generate:

1. A compelling episode title.

2. A Spotify episode description using this structure:

Opening hook paragraph.

"In this episode of Warp & Wire: Worlds & Wonders,
we dive into..."

Three bolded bullet points formatted like:

**Topic Name:** Explanation

Finish with a thought-provoking question.

IMPORTANT:

Return ONLY valid JSON.

Use this exact structure:

{{
    "title": "Episode Title",
    "description": "Spotify episode description",
    "dialogue": [
        {{
            "speaker": "HostA",
            "text": "Welcome back to Warp & Wire..."
        }},
        {{
            "speaker": "HostB",
            "text": "Today we're looking at..."
        }}
    ]
}}
"""

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )

    if not response.text:
        raise RuntimeError(
            "Gemini returned an empty response."
        )

    episode_data = json.loads(response.text)

    required_fields = [
        "title",
        "description",
        "dialogue"
    ]

    for field in required_fields:
        if field not in episode_data:
            raise ValueError(
                f"Missing required field: {field}"
            )

    if not episode_data["dialogue"]:
        raise ValueError(
            "Gemini generated no podcast dialogue."
        )

    print("Podcast script generated successfully.")

    return episode_data


# ============================================================
# 3. GENERATE TWO VOICES AND BUILD MP3
# ============================================================

async def build_audio(dialogue, output_filename):

    print("Generating podcast audio...")

    combined = AudioSegment.silent(
        duration=500
    )

    pause = AudioSegment.silent(
        duration=300
    )

    voices = {
        "HostA": "en-US-AndrewNeural",
        "HostB": "en-US-AvaNeural"
    }

    for i, line in enumerate(dialogue):

        temp_file = f"temp_{i}.mp3"

        speaker = line["speaker"]
        text = line["text"]

        voice = voices.get(
            speaker,
            "en-US-AndrewNeural"
        )

        print(
            f"Generating dialogue segment {i + 1} "
            f"of {len(dialogue)}"
        )

        communicate = edge_tts.Communicate(
            text,
            voice
        )

        try:
            await communicate.save(temp_file)

            segment = AudioSegment.from_mp3(
                temp_file
            )

            combined += segment + pause

        finally:
            if os.path.exists(temp_file):
                os.remove(temp_file)

    combined.export(
        output_filename,
        format="mp3",
        bitrate="64k"
    )

    print(
        f"Podcast audio saved as {output_filename}"
    )


# ============================================================
# 4. EMAIL FINISHED PODCAST
# ============================================================

def send_email(title, description, mp3_path):

    print("Preparing podcast email...")

    email_user = os.environ["EMAIL_USER"]
    email_pass = os.environ["EMAIL_PASS"]

    msg = EmailMessage()

    msg["Subject"] = (
        f"New Warp & Wire Episode Ready: {title}"
    )

    msg["From"] = email_user
    msg["To"] = email_user

    body = f"""
Your new Warp & Wire podcast episode is ready!

EPISODE TITLE:

{title}


SPOTIFY DESCRIPTION:

{description}


The completed MP3 is attached.

Upload the episode to Spotify for Podcasters
when you're ready.
"""

    msg.set_content(body)

    with open(mp3_path, "rb") as audio_file:

        msg.add_attachment(
            audio_file.read(),
            maintype="audio",
            subtype="mpeg",
            filename=os.path.basename(mp3_path)
        )

    print("Connecting to Gmail SMTP server...")

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com",
            465,
            timeout=60
        ) as smtp:

            print("Connected to Gmail SMTP server.")

            smtp.login(
                email_user,
                email_pass
            )

            print("Gmail authentication successful.")

            smtp.send_message(msg)

            print("Email accepted by Gmail.")

    except smtplib.SMTPAuthenticationError as error:
        print("ERROR: Gmail rejected the email credentials.")
        print(f"SMTP error: {error}")
        raise

    except (OSError, smtplib.SMTPException) as error:
        print(
            f"ERROR: Gmail SMTP connection or delivery failed: "
            f"{type(error).__name__}: {error}"
        )
        raise

    print("Podcast email sent successfully!")
# ============================================================
# 5. MAIN AUTOMATED PODCAST WORKFLOW
# ============================================================

def main():

    print("=" * 50)
    print("WARP & WIRE AUTOMATED PODCAST GENERATOR")
    print("=" * 50)

    print("Step 1: Collecting technology news...")

    news = get_weekly_headlines()

    print("Step 2: Generating podcast script...")

    episode_data = generate_content(news)

    print("Step 3: Building podcast audio...")

    date_str = datetime.now().strftime(
        "%Y-%m-%d"
    )

    mp3_filename = (
        f"Warp_And_Wire_{date_str}.mp3"
    )

    asyncio.run(
        build_audio(
            episode_data["dialogue"],
            mp3_filename
        )
    )

    print("Step 4: Emailing completed podcast...")

    send_email(
        episode_data["title"],
        episode_data["description"],
        mp3_filename
    )

    print("=" * 50)
    print("PODCAST GENERATION COMPLETED SUCCESSFULLY")
    print("=" * 50)


if __name__ == "__main__":
    main()
