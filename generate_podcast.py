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

# 1. FETCH WEEKLY BIG TECH & ECONOMICS NEWS
RSS_FEEDS = [
    "https://feeds.arstechnica.com/arstechnica/index",
    "https://www.theverge.com/rss/index.xml",
    "https://www.cnbc.com/id/10001147/device/rss/rss.html"
]

def get_weekly_headlines():
    articles = []
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:4]:
            articles.append(f"- {entry.title}: {entry.get('summary', '')[:250]}")
    return "\n".join(articles)

# 2. GENERATE SCRIPT & SPOTIFY DESCRIPTION
def generate_content(news_summary):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    
    prompt = f"""
    You are the producer for the podcast 'Warp & Wire: Worlds & Wonders', which covers big business technology and its ripple effects on everyday economics, supply chains, and consumers.
    
    Based on this week's tech/business news:
    {news_summary}
    
    Pick the single most compelling overarching economic theme connecting 2-3 of these stories. Write a ~900-word (approx. 6-minute) engaging, conversational podcast script between two hosts: Alex (HostA) and Maya (HostB). 
    - Keep dialogue punchy, natural, and analytical.
    - Do NOT include stage directions like [laughs] or *sighs* in the text, as a TTS engine will read them aloud.
    - Also generate a catchy episode title and a Spotify description matching this exact style:
      Hook paragraph -> "In this episode of Warp & Wire: Worlds & Wonders, we dive into..." -> 3 bolded bullet points (**Topic Name:** explanation) -> closing question.

    Return ONLY valid JSON with this exact schema:
    {{
        "title": "Episode Title",
        "description": "Formatted Spotify description",
        "dialogue": [
            {{"speaker": "HostA", "text": "Welcome back to Warp & Wire..."}},
            {{"speaker": "HostB", "text": "Today we're looking at..."}}
        ]
    }}
    """
    
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json")
    )
    return json.loads(response.text)

# 3. SYNTHESIZE VOICES & MIX MP3
async def build_audio(dialogue, output_filename):
    combined = AudioSegment.silent(duration=500)
    pause = AudioSegment.silent(duration=300)
    
    voices = {
        "HostA": "en-US-AndrewNeural",
        "HostB": "en-US-AvaNeural"
    }
    
    for i, line in enumerate(dialogue):
        temp_file = f"temp_{i}.mp3"
        voice = voices.get(line["speaker"], "en-US-AndrewNeural")
        communicate = edge_tts.Communicate(line["text"], voice)
        await communicate.save(temp_file)
        
        segment = AudioSegment.from_mp3(temp_file)
        combined += segment + pause
        os.remove(temp_file)
        
    combined.export(output_filename, format="mp3", bitrate="64k")

# 4. EMAIL EPISODE TO YOU FOR SPOTIFY UPLOAD
def send_email(title, description, mp3_path):
    msg = EmailMessage()
    msg["Subject"] = f"New Warp & Wire Episode Ready: {title}"
    msg["From"] = os.environ["EMAIL_USER"]
    msg["To"] = os.environ["EMAIL_USER"]
    
    body = f"EPISODE TITLE:\n{title}\n\nSPOTIFY DESCRIPTION:\n{description}"
    msg.set_content(body)
    
    with open(mp3_path, "rb") as f:
        msg.add_attachment(f.read(), maintype="audio", subtype="mpeg", filename=mp3_path)
        
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(os.environ["EMAIL"], os.environ["PASS"])
        smtp.send_message(msg)

if __name__ == "__main__":
    news = get_weekly_headlines()
    episode_data = generate_content(news)
    
    date_str = datetime.now().strftime("%Y-%m-%d")
    mp3_filename = f"Warp_And_Wire_{date_str}.mp3"
    
    asyncio.run(build_audio(episode_data["dialogue"], mp3_filename))
    send_email(episode_data["title"], episode_data["description"], mp3_filename)
