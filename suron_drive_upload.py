import os, re, json, subprocess, textwrap
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload, MediaFileUpload
from PIL import Image, ImageDraw, ImageFont
import io

FOLDER_ID = "1beTlRqDABXa8amE9pZDz1Z9Q7i_BGCoI"
STATE = Path("suron_uploaded_ids.json")
WORK = Path("suron_work")
WORK.mkdir(exist_ok=True)
SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
]

def creds():
    required = ["SURON_YOUTUBE_CLIENT_ID", "SURON_YOUTUBE_CLIENT_SECRET", "SURON_YOUTUBE_REFRESH_TOKEN"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        raise RuntimeError("Missing GitHub Secrets: " + ", ".join(missing))
    return Credentials(
        None,
        refresh_token=os.environ["SURON_YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["SURON_YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["SURON_YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES,
    )

def safe_title(filename):
    name = re.sub(r"\.(mp3|m4a|wav|flac|ogg)$", "", filename, flags=re.I)
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:95] or "Suron Ka Safar - Original Music"

def make_thumbnail(title, path):
    img = Image.new("RGB", (1280, 720), (20, 20, 38))
    d = ImageDraw.Draw(img)
    # simple cinematic equalizer artwork, generated locally
    for i in range(42):
        x = 55 + i * 28
        h = 70 + ((i * 37) % 210)
        d.rounded_rectangle((x, 570-h, x+13, 570), radius=6, fill=(125, 90 + (i*3)%100, 210))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 66)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    except Exception:
        font = small = ImageFont.load_default()
    lines = textwrap.wrap(title, width=25)[:2]
    y = 190
    for line in lines:
        d.text((70, y), line, font=font, fill="white", stroke_width=2, stroke_fill=(10,10,20))
        y += 85
    d.text((72, 395), "SURON KA SAFAR", font=small, fill=(220, 205, 255))
    img.save(path, quality=92)

def main():
    c = creds()
    drive = build("drive", "v3", credentials=c, cache_discovery=False)
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    done = json.loads(STATE.read_text()) if STATE.exists() else {}
    q = f"'{FOLDER_ID}' in parents and trashed=false"
    page = None
    files = []
    while True:
        res = drive.files().list(
            q=q, pageSize=100, pageToken=page,
            fields="nextPageToken,files(id,name,mimeType,size)"
        ).execute()
        files.extend(res.get("files", []))
        page = res.get("nextPageToken")
        if not page: break

    candidates = [f for f in files if f["name"].lower().endswith((".mp3",".m4a",".wav",".flac",".ogg")) and f["id"] not in done]
    print(f"Found {len(candidates)} new audio file(s).")
    for f in candidates:
        # Only upload audio files; originals remain untouched in Drive.
        audio = WORK / f["id"]
        request = drive.files().get_media(fileId=f["id"])
        with io.FileIO(audio, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            finished = False
            while not finished:
                _, finished = downloader.next_chunk()
        title = safe_title(f["name"])
        thumb = WORK / (f["id"] + ".jpg")
        video = WORK / (f["id"] + ".mp4")
        make_thumbnail(title, thumb)
        subprocess.run([
            "ffmpeg","-y","-loop","1","-i",str(thumb),"-i",str(audio),
            "-c:v","libx264","-tune","stillimage","-c:a","aac","-b:a","192k",
            "-pix_fmt","yuv420p","-shortest","-movflags","+faststart",str(video)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        body = {
            "snippet": {
                "title": title[:100],
                "description": f"{title}\n\nPresented by Suron Ka Safar.\n\n#SuronKaSafar #Music",
                "tags": ["Suron Ka Safar", "music", "song"],
                "categoryId": "10"
            },
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
        }
        response = yt.videos().insert(
            part="snippet,status", body=body,
            media_body=MediaFileUpload(str(video), mimetype="video/mp4", resumable=True)
        ).execute()
        done[f["id"]] = response.get("id", "uploaded")
        STATE.write_text(json.dumps(done, indent=2))
        print(f"Uploaded: {title} -> {response.get('id')}")
    print("Queue finished. Drive originals were not deleted.")

if __name__ == "__main__":
    main()
