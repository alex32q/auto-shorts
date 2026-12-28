"""Hindi mystery and amazing-facts Shorts auto-maker."""
import os, sys, re, json, random, subprocess, textwrap, asyncio, pathlib, datetime
import requests

W, H = 720, 1280
WORK = pathlib.Path("work")
WORK.mkdir(exist_ok=True)
USED = pathlib.Path("used_topics.txt")

GEMINI_KEY = os.getenv("GEMINI_API_KEY", "").strip()
PEXELS_KEY = os.getenv("PEXELS_API_KEY", "").strip()
PIXABAY_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-flash-latest"
VOICE = os.getenv("VOICE", "").strip() or "hi-IN-SwaraNeural"
PRIVACY = os.getenv("PRIVACY", "").strip() or "private"
NICHE = (os.getenv("NICHE", "").strip() or "mystery").lower()  # "mystery" ya "facts"
CREDITS = []  # Wikimedia photos ke credits (description mein jaate hain)

if NICHE == "mystery":
    NICHE_TEXT = ("intriguing, TRUE-based mystery topic: ancient and temple mysteries (architecture, archaeology, "
                  "puzzling engineering, historical riddles) OR eerie documented unsolved mysteries and folklore/legends "
                  "(horror-flavored mood but NEVER graphic)")
    NICHE_ANGLE = "mystery/history/archaeology/folklore"
    EVERGREEN_EX = ("'Why can't anyone explain the Kailasa Temple?', 'What is inside the sealed Vault B?', "
                    "'Who built the Nazca Lines?'")
    NICHE_RULES = (
        "- ACCURACY: clearly separate what is KNOWN (documented/archaeological), what is LEGEND or folklore "
        "(say 'Legend says...'), and what is THEORY (say 'Some researchers suggest...' or 'Nobody knows'). "
        "Never present ghosts, curses or supernatural claims as real facts. Never repeat popular myths that are debunked.\n"
        "- SAFETY: no gore, no graphic death details, no naming private or living people, no real crime victims, "
        "no blaming any religion or community. Treat temples and sacred places with respect. Keep it advertiser-friendly.\n"
        "- Mood: eerie and curious. If the mystery is unsolved, end the payoff with an open question.\n")
else:
    NICHE_TEXT = "surprising, TRUE, verifiable fact/knowledge topic (science or history)"
    NICHE_ANGLE = "science/history/nature/space/human-body/technology fact"
    EVERGREEN_EX = "'Why is the ocean salty?', 'How do airplanes stay up?', 'What happens if...'"
    NICHE_RULES = ""


def die(msg):
    print("\nERROR:", msg)
    sys.exit(1)


def check_secrets():
    missing = [n for n in ["GEMINI_API_KEY", "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
               if not os.getenv(n, "").strip()]
    if missing:
        die(f"Ye GitHub secrets missing/khali hain: {', '.join(missing)}. "
            "Settings > Secrets and variables > Actions mein naam bilkul same rakho.")
    if not PIXABAY_KEY and not PEXELS_KEY:
        print("WARNING: Pixabay/Pexels key nahi hai, plain background use hoga.")


def find_font():
    for p in ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"]:
        if os.path.exists(p):
            return p
    try:
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold"], capture_output=True, text=True)
        if out.stdout.strip() and os.path.exists(out.stdout.strip()):
            return out.stdout.strip()
    except Exception:
        pass
    return None


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("COMMAND FAILED:", " ".join(cmd[:8]), "...")
        print(r.stderr[-1800:])
        die("ffmpeg/ffprobe step fail hua (upar ka log dekho).")
    return r


# ---------- 1. Script ----------
def get_trends():
    """Google Trends India ke 10 trending searches (public RSS, key nahi chahiye). Fail ho to []"""
    try:
        import xml.etree.ElementTree as ET
        r = requests.get("https://trends.google.com/trending/rss?geo=IN",
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        out = []
        for item in root.iter("item"):
            title, traffic, news = "", "", []
            for ch in item:
                tag = ch.tag.split("}")[-1]
                if tag == "title":
                    title = (ch.text or "").strip()
                elif tag == "approx_traffic":
                    traffic = (ch.text or "").strip()
                elif tag == "news_item":
                    for sub in ch:
                        if sub.tag.split("}")[-1] == "news_item_title" and sub.text:
                            news.append(sub.text.strip())
            if title:
                out.append({"title": title, "traffic": traffic, "news": news[:2]})
        print("Trends mile:", [t["title"] for t in out])
        return out[:10]
    except Exception as e:
        print("Google Trends fetch fail (evergreen topic use hoga):", e)
        return []


def make_script():
    used = USED.read_text().splitlines()[-60:] if USED.exists() else []
    use_trend = random.random() < float(os.getenv("TREND_RATIO", "0.3"))  # ~30% videos trend par, 70% evergreen
    trends = get_trends() if use_trend else []
    trend_text = "; ".join(
        f"{t['title']} ({t['traffic']}) - news: {' | '.join(t['news'])}" for t in trends
    ) or "not available today"
    if trends:
        topic_rule = (
            f"Google Trends India right now: {trend_text}\n"
            "TOPIC CHOICE: if one of these trends can be tied to a TRUE, verifiable " + NICHE_ANGLE +
            " angle, build the video on that angle and put the trend keyword in the title and tags. "
            "IMPORTANT: make the facts timeless, so the video is still useful and interesting a year from now "
            "(e.g. trending meteor shower -> 'why meteors glow', not 'tonight's shower'). "
            "SKIP trends about people, celebrities, sports results, politics, crime, disasters, deaths, lawsuits, "
            "health advice or breaking news. If no trend fits, use the evergreen rule below.\n"
        )
    else:
        topic_rule = ""
    topic_rule += (
        "EVERGREEN RULE: choose a timeless topic that people actively SEARCH on Google/YouTube, phrased like a real "
        f"question (e.g. {EVERGREEN_EX}). "
        "Put that exact searchable question or phrase in the title. The facts must stay true for years. "
        "Never make a video you are not confident is accurate.\n"
    )
    prompt = f"""You are an expert Hindi YouTube Shorts scriptwriter for viewers in India. Pick one {NICHE_TEXT}.
Do not repeat these topics: {used}

{topic_rule}

Rules:
- Language: natural, simple conversational Hindi (देवनागरी script only). Write for Indian viewers. Use familiar Indian context and metric units.
- HOOK: first scene must be a short, surprising Hindi question or statement that grabs attention in 2 seconds. Do not start with नमस्कार, क्या आप जानते हैं, आज हम, or इस वीडियो में. Create curiosity and reveal the answer near the end.
- Pacing: total narration 58-68 Hindi words for about 30 seconds, split into exactly 8 short scenes. Keep each line brief, one idea per scene, no filler.
- Ending: second-last scene gives the answer/payoff. Last scene is a natural Hindi CTA (max 7 words), preferably a specific comment question or follow prompt. Vary it; do not repeat the same CTA every time.
{NICHE_RULES}- Only include facts you are highly confident are correct. No doubtful claims, no made-up statistics.
- Each scene has 'real_photo_query': the exact name of the REAL place/object/site shown (e.g. 'Kailasa Temple Ellora', 'Nazca Lines'), or an empty string if the scene is abstract. It is used to find a real copyright-free photo.
- Each scene has 'image_prompt': a vivid English description (15-25 words) of ONE concrete, photorealistic, cinematic vertical image that literally shows what that scene says (subject, setting, lighting). No text, no logos, no real named people, no celebrity faces.
- Each scene also has 'keywords': 3 stock-video search phrases (1-3 words, concrete things, specific to generic) as backup.
- Title: Hindi, max 70 characters, specific and curiosity-driven without false clickbait. Description in Hindi; first line asks a relevant question, then 1-2 short lines and 3-5 hashtags. Tags may be Hindi or English search phrases.

Return ONLY JSON in this format:
{{"topic": "...", "trend_used": "trend name or none", "title": "...", "description": "...", "tags": ["..."],
 "scenes": [{{"narration": "...", "real_photo_query": "...", "image_prompt": "...", "keywords": ["...", "...", "..."]}}]}}"""
    models = list(dict.fromkeys([GEMINI_MODEL, "gemini-flash-latest", "gemini-3.1-flash-lite",
                                 "gemini-3-flash-preview", "gemini-2.5-flash"]))
    last = ""
    for m in models:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                headers={"x-goog-api-key": GEMINI_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}},
                timeout=180,
            )
        except Exception as e:
            last = f"{m}: network error {e}"
            print(last)
            continue
        if r.status_code != 200:
            last = f"{m}: HTTP {r.status_code} {r.text[:300]}"
            print("Gemini model fail ->", last)
            continue
        try:
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            text = text.replace("```json", "").replace("```", "").strip()
            data = json.loads(text)
            if isinstance(data, list):
                data = data[0]
            assert data["scenes"] and data["title"]
            print("Gemini model used:", m)
            return data
        except Exception as e:
            last = f"{m}: response parse fail {e}"
            print(last)
    die("Gemini se script nahi mili. Aakhri error: " + last +
        "  (Agar 'API key not valid' ya 403 hai to GEMINI_API_KEY secret dobara check karo.)")


# ---------- 2. Voice ----------
def make_voice(text, path):
    try:
        import edge_tts

        async def go():
            await edge_tts.Communicate(text, VOICE, rate="+8%").save(str(path))

        asyncio.run(go())
        if path.stat().st_size < 1000:
            raise RuntimeError("audio khali aaya")
    except Exception as e:
        print("edge-tts fail, gTTS backup use ho raha hai:", e)
        try:
            from gtts import gTTS
            gTTS(text, lang="hi", tld="co.in").save(str(path))
        except Exception as e2:
            die(f"Voice dono tareeke se fail: {e2}")


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.stdout.strip())


# ---------- 3. Visuals ----------
def get_wiki_image(query, idx):
    """Wikimedia Commons se asli photo: sirf Public Domain / CC0 / CC BY (SA, NC, ND nahi). Credit save hota hai."""
    if not query:
        return None
    try:
        r = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            params={"action": "query", "generator": "search", "gsrsearch": query, "gsrnamespace": 6,
                    "gsrlimit": 15, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime",
                    "iiurlwidth": 1280, "format": "json"},
            headers={"User-Agent": "auto-shorts/1.0 (personal educational project)"}, timeout=30)
        r.raise_for_status()
        pages = (r.json().get("query") or {}).get("pages", {})
        for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            ii = (pg.get("imageinfo") or [{}])[0]
            md = ii.get("extmetadata", {})
            lic = md.get("LicenseShortName", {}).get("value", "")
            ll = lic.lower()
            free = ("public domain" in ll or ll.startswith("cc0") or ll.startswith("pd")
                    or (ll.startswith("cc by") and not any(x in ll for x in ("-sa", " sa", "-nc", "-nd", " nc", " nd"))))
            if not free or ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < 800:
                continue
            url = ii.get("thumburl") or ii.get("url")
            data = requests.get(url, headers={"User-Agent": "auto-shorts/1.0"}, timeout=120).content
            if len(data) < 20000:
                continue
            path = WORK / f"wiki{idx}.jpg"
            path.write_bytes(data)
            artist = re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip()[:60] or "Unknown author"
            CREDITS.append(f"{artist} ({lic}) via Wikimedia Commons")
            print(f"  scene {idx + 1} real photo: {pg.get('title')} [{lic}]")
            return path
    except Exception as e:
        print("Wikimedia fail:", e)
    return None


def get_image(prompt, idx):
    """Free AI image (Pollinations). Fail ho to None -> stock clip backup."""
    if not prompt:
        return None
    style = ", photorealistic, cinematic lighting, sharp focus, vertical 9:16, no text, no watermark"
    for attempt in range(2):
        try:
            url = ("https://image.pollinations.ai/prompt/" + requests.utils.quote(prompt + style) +
                   f"?width=720&height=1280&model=flux&nologo=true&seed={random.randint(1, 10**6)}")
            r = requests.get(url, timeout=120)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image") and len(r.content) > 20000:
                path = WORK / f"img{idx}.jpg"
                path.write_bytes(r.content)
                return path
            print(f"  image try {attempt + 1} fail: HTTP {r.status_code}")
        except Exception as e:
            print(f"  image try {attempt + 1} error: {e}")
    return None


def get_clip_pixabay(keyword, idx):
    try:
        r = requests.get("https://pixabay.com/api/videos/",
                         params={"key": PIXABAY_KEY, "q": keyword, "per_page": 20, "safesearch": "true"},
                         timeout=60)
        r.raise_for_status()
        hits = r.json().get("hits", [])
        if not hits:
            return None
        v = random.choice(hits)["videos"]
        url = (v.get("medium") or v.get("small") or v.get("tiny") or {}).get("url")
        if not url:
            return None
        path = WORK / f"clip{idx}.mp4"
        path.write_bytes(requests.get(url, timeout=120).content)
        return path
    except Exception as e:
        print("Pixabay fail:", e)
        return None


def get_clip_pexels(keyword, idx):
    try:
        r = requests.get("https://api.pexels.com/videos/search", headers={"Authorization": PEXELS_KEY},
                         params={"query": keyword, "orientation": "portrait", "per_page": 10}, timeout=60)
        r.raise_for_status()
        videos = r.json().get("videos", [])
        if not videos:
            return None
        v = random.choice(videos)
        files = [f for f in v["video_files"] if f.get("width") and 500 <= f["width"] <= 1100] or v["video_files"]
        f = sorted(files, key=lambda x: x.get("width", 0))[0]
        path = WORK / f"clip{idx}.mp4"
        path.write_bytes(requests.get(f["link"], timeout=120).content)
        return path
    except Exception as e:
        print("Pexels fail:", e)
        return None


def get_clip(keywords, idx):
    if isinstance(keywords, str):
        keywords = [keywords]
    for kw in keywords:
        clip = get_clip_pixabay(kw, idx) if PIXABAY_KEY else None
        if not clip and PEXELS_KEY:
            clip = get_clip_pexels(kw, idx)
        if clip:
            print(f"  scene {idx + 1} clip keyword: {kw}")
            return clip
    return None


# ---------- 4. Scene render ----------
FONT = find_font()


def caption_filters(idx, narration, dur):
    """2-word UPPERCASE captions, bold outline, awaaz ke time par badalte hain."""
    words = narration.upper().replace("\n", " ").split()
    chunks = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)]
    total = sum(len(c) for c in chunks) or 1
    font_opt = f"fontfile={FONT}:" if FONT else ""
    color = "yellow" if idx == 0 else "white"  # hook scene yellow
    parts, t = [], 0.0
    for j, c in enumerate(chunks):
        d = dur * len(c) / total
        f = WORK / f"cap{idx}_{j}.txt"
        f.write_text(textwrap.fill(c, 13), encoding="utf-8")
        parts.append(
            f"drawtext={font_opt}textfile={f}:fontsize=64:fontcolor={color}:"
            "borderw=7:bordercolor=black:shadowx=3:shadowy=3:shadowcolor=black@0.6:line_spacing=6:"
            f"x=(w-text_w)/2:y=h*0.58:enable='between(t,{t:.2f},{t + d:.2f})'"
        )
        t += d
    return ",".join(parts)


def render_scene(idx, narration, clip, audio, img=None):
    dur = duration(audio)
    caps = caption_filters(idx, narration, dur)
    if img:
        n = int(dur * 30) + 6
        if idx % 2 == 0:
            z = "min(zoom+0.0009,1.30)"  # zoom in
        else:
            z = "if(eq(on,1),1.30,max(zoom-0.0009,1.0))"  # zoom out
        vf = (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
              f"zoompan=z='{z}':d={n}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,"
              f"{caps},format=yuv420p")
        vin = ["-i", str(img)]
    else:
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,"
              f"{caps},format=yuv420p")
        vin = (["-stream_loop", "-1", "-i", str(clip)] if clip
               else ["-f", "lavfi", "-i", f"color=c=0x1a1a2e:s={W}x{H}:r=30"])
    out = WORK / f"scene{idx}.mp4"
    run(["ffmpeg", "-y", *vin, "-i", str(audio), "-vf", vf, "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
         "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", str(out)])
    return out


# ---------- 5. Upload ----------
def build_status():
    """PRIVACY=public -> seedha public. PUBLISH_DELAY_HOURS>0 -> private upload, YouTube itna time baad khud public kar dega."""
    status = {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False}
    try:
        delay = float(os.getenv("PUBLISH_DELAY_HOURS", "0") or 0)
    except ValueError:
        delay = 0
    if delay > 0:
        when = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=delay)
        status["privacyStatus"] = "private"
        status["publishAt"] = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        print("Video scheduled to go public at (UTC):", status["publishAt"])
    return status


def upload(video, data):
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from googleapiclient.errors import HttpError
    except Exception as e:
        die(f"Google libraries import fail: {e}")
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"].strip(),
                        token_uri="https://oauth2.googleapis.com/token",
                        client_id=os.environ["YT_CLIENT_ID"].strip(),
                        client_secret=os.environ["YT_CLIENT_SECRET"].strip(),
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    body = {
        "snippet": {"title": data["title"][:100],
                    "description": data.get("description", "") + "\n\n#Shorts",
                    "tags": data.get("tags", [])[:15], "categoryId": "27",
                    "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
        "status": build_status(),
    }
    try:
        yt = build("youtube", "v3", credentials=creds)
        req = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        print("UPLOADED! Video ID:", resp["id"])
    except HttpError as e:
        die(f"YouTube upload fail: HTTP {e.resp.status} {e.content[:600]}")
    except Exception as e:
        msg = str(e)
        hint = ""
        if "invalid_grant" in msg or "unauthorized_client" in msg or "invalid_client" in msg:
            hint = " -> YT_REFRESH_TOKEN / CLIENT_ID / CLIENT_SECRET galat ya expire hain. Token dobara lo."
        die(f"YouTube auth/upload fail: {msg}{hint}")


def main():
    check_secrets()
    data = make_script()
    print("Topic:", data.get("topic"), "|", data["title"])
    scenes = []
    for i, s in enumerate(data["scenes"]):
        audio = WORK / f"voice{i}.mp3"
        make_voice(s["narration"], audio)
        img = get_wiki_image(s.get("real_photo_query"), i) or get_image(s.get("image_prompt"), i)
        clip = None if img else get_clip(s.get("keywords") or s.get("keyword") or ["nature"], i)
        print(f"  scene {i + 1} visual:", "photo/AI image" if img else ("stock clip" if clip else "plain bg"))
        scenes.append(render_scene(i, s["narration"], clip, audio, img))
        print(f"Scene {i + 1}/{len(data['scenes'])} done")
    lst = WORK / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in scenes))
    final = WORK / "final.mp4"
    joined = WORK / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    run(["ffmpeg", "-y", "-i", str(joined), "-vf", "tpad=stop_mode=clone:stop_duration=30", "-af", "apad", "-t", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-c:a", "aac", "-b:a", "128k", str(final)])
    print("Final video length:", round(duration(final), 1), "sec (target 30)")
    if CREDITS:
        data["description"] = data.get("description", "") + "\n\nImage credits: " + "; ".join(dict.fromkeys(CREDITS))[:900]
    upload(final, data)
    with USED.open("a") as f:
        f.write(str(data.get("topic", data["title"])).replace("\n", " ") + "\n")


if __name__ == "__main__":
    main()
