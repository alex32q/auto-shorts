import os, re, json, subprocess, textwrap, io, base64, urllib.request, urllib.error, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload

FOLDER_ID = "1YKEQ-fRJ8H1-LUyDlCgzT45cJXjDc2n2"
STATE = Path("suron_uploaded_ids.json")
WORK = Path("suron_work")
WORK.mkdir(exist_ok=True)
SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]

def creds():
    required = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing GitHub Secrets: " + ", ".join(missing))
    return Credentials(
        None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"], scopes=SCOPES,
    )

def clean_filename(filename):
    name = re.sub(r"\.(mp3|m4a|wav|flac|ogg)$", "", filename, flags=re.I)
    name = re.sub(r"\(\s*\d+\s*\)$", "", name)
    name = re.sub(r"[_\-]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()

def audio_ai_details(audio_path):
    """Best-effort lyric-based title and mood extraction; never claims artist identity."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY not set; using cleaned filename as fallback title.")
        return None
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            check=True, capture_output=True, text=True
        )
        duration = max(1.0, float(probe.stdout.strip()))
        clips = []
        for index, fraction in enumerate((0.28, 0.62)):
            start = max(0.0, min(duration - 18.0, duration * fraction))
            clip = WORK / f"analysis_{audio_path.stem}_{index}.mp3"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", str(start), "-i", str(audio_path),
                 "-t", "18", "-vn", "-ac", "1", "-ar", "16000",
                 "-b:a", "48k", str(clip)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
            )
            clips.append(clip)
        parts = [{
            "inline_data": {
                "mime_type": "audio/mpeg",
                "data": base64.b64encode(p.read_bytes()).decode("ascii")
            }
        } for p in clips if p.exists() and p.stat().st_size]
        prompt = (
            "Listen to these short excerpts from one song. Identify the clearest title "
            "suggested by the sung lyrics, especially a repeated hook/refrain. Do not "
            "invent an artist, film, year, or official title. If the lyrics do not make "
            "a title clear, return an empty song_title. Also describe the musical mood "
            "in 2-4 words for a thumbnail. Return ONLY valid JSON with keys "
            "song_title, mood, confidence (0 to 1), lyric_hint. The title should be "
            "short, natural, and in the language/script of the lyrics."
        )
        payload = {"contents": [{"parts": [{"text": prompt}, *parts]}],
                   "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
        req = urllib.request.Request(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key=" + api_key,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(req, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        details = json.loads(raw)
        title = str(details.get("song_title", "")).strip()
        confidence = float(details.get("confidence", 0))
        if title and confidence >= 0.60:
            details["song_title"] = title[:90]
            details["mood"] = str(details.get("mood", "Soulful melody"))[:40]
            print("AI lyric analysis found a likely title:", details["song_title"])
            return details
        print("AI could not confidently identify a title; using filename fallback.")
    except Exception as e:
        print("AI audio analysis unavailable; using filename fallback:", str(e)[:300])
    return None

def choose_title(audio_path, details):
    if details and details.get("song_title"):
        return details["song_title"]
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format_tags=title",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
            capture_output=True, text=True, check=True
        )
        embedded = result.stdout.strip()
        if embedded:
            return embedded[:90]
    except Exception:
        pass
    return "Suron Ka Safar - New Song"

def make_thumbnail(title, mood, path):
    W, H = 1280, 720
    img = Image.new("RGB", (W, H))
    px = img.load()
    top = (12, 15, 38)
    bottom = (66, 26, 82)
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] * (1-t) + bottom[i] * t) for i in range(3))
        for x in range(W):
            glow = max(0, 1 - math.sqrt(((x-970)/700)**2 + ((y-260)/500)**2))
            px[x, y] = tuple(min(255, int(c[i] + glow * (32 if i == 0 else 18 if i == 1 else 52))) for i in range(3))
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse((790, -150, 1390, 450), outline=(235, 180, 255, 70), width=3)
    d.ellipse((850, -90, 1330, 390), outline=(235, 180, 255, 45), width=2)
    d.ellipse((930, 10, 1260, 340), fill=(180, 90, 220, 24), outline=(255,255,255,50), width=2)
    # Equalizer-style sound waves and glowing dots
    for i in range(54):
        x = 690 + i * 10
        h = 24 + int((math.sin(i * 0.56) + 1) * 42) + (i % 7) * 5
        d.rounded_rectangle((x, 595-h, x+5, 595+h//3), radius=3,
                            fill=(207, 155, 255, 150 if i % 3 else 220))
    for i in range(70):
        x = (i * 173) % W
        y = (i * 97) % H
        d.ellipse((x, y, x+3, y+3), fill=(255,255,255,90))
    try:
        bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 66)
        medium = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 30)
        brand = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
    except Exception:
        bold = medium = brand = ImageFont.load_default()
    d.rounded_rectangle((64, 58, 390, 112), radius=22, fill=(255,255,255,24), outline=(235,205,255,100), width=1)
    d.text((88, 70), "♪  SURON KA SAFAR", font=brand, fill=(245,225,255,255))
    wrapped = textwrap.wrap(title, width=23)[:3]
    y = 205 if len(wrapped) < 3 else 165
    for line in wrapped:
        d.text((70, y+4), line, font=bold, fill=(5,5,20,180), stroke_width=3, stroke_fill=(5,5,20,160))
        d.text((66, y), line, font=bold, fill=(255,255,255,255), stroke_width=1, stroke_fill=(210,175,255,255))
        y += 83
    d.text((72, 485), (mood or "A soulful musical journey").upper(), font=medium, fill=(226,202,255,255))
    d.rounded_rectangle((70, 545, 360, 552), radius=3, fill=(207,150,255,230))
    img.save(path, quality=94)

def main():
    c = creds()
    drive = build("drive", "v3", credentials=c, cache_discovery=False)
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    done = json.loads(STATE.read_text()) if STATE.exists() else {}
    q = f"'{FOLDER_ID}' in parents and trashed=false"
    page, files = None, []
    while True:
        res = drive.files().list(q=q, pageSize=100, pageToken=page,
            fields="nextPageToken,files(id,name,mimeType,size)").execute()
        files.extend(res.get("files", []))
        page = res.get("nextPageToken")
        if not page:
            break
    candidates = [f for f in files if f["name"].lower().endswith(
        (".mp3", ".m4a", ".wav", ".flac", ".ogg")) and f["id"] not in done]
    print(f"Found {len(candidates)} new audio file(s).")
    for f in candidates:
        audio = WORK / f["id"]
        request = drive.files().get_media(fileId=f["id"])
        with io.FileIO(audio, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            finished = False
            while not finished:
                _, finished = downloader.next_chunk()
        details = audio_ai_details(audio)
        title = choose_title(audio, details)
        mood = details.get("mood", "A soulful musical journey") if details else "A soulful musical journey"
        thumb = WORK / (f["id"] + ".jpg")
        video = WORK / (f["id"] + ".mp4")
        make_thumbnail(title, mood, thumb)
        subprocess.run([
            "ffmpeg", "-y", "-loop", "1", "-i", str(thumb), "-i", str(audio),
            "-c:v", "libx264", "-tune", "stillimage", "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p", "-shortest", "-movflags", "+faststart", str(video)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        body = {"snippet": {
            "title": title[:100],
            "description": f"{title}\n\nPresented by Suron Ka Safar.\n\n#SuronKaSafar #Music",
            "tags": ["Suron Ka Safar", "music", "song"], "categoryId": "10"
        }, "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
        response = yt.videos().insert(part="snippet,status", body=body,
            media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True)).execute()
        done[f["id"]] = response.get("id", "uploaded")
        STATE.write_text(json.dumps(done, indent=2))
        print(f"Uploaded: {title} -> {response.get('id')}")
    print("Queue finished. Drive originals were not deleted.")

if __name__ == "__main__":
    main()
