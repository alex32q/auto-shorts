import json, os, sys, time
from pathlib import Path
import requests

KEY = os.environ["FREE_AI_API_KEY"].strip()
BASE = "https://api.free.ai"
OUT = Path("music_test")
OUT.mkdir(exist_ok=True)
headers = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}

lyrics = """[Verse]
Raat ke taaron mein tera naam likha
Dil ne chupke se ek paigaam likha
[Chorus]
Suron ka safar, dil se dil tak
Apni si dhun, har pal har pal"""

payload = {
    "model": "minimax-music3",
    "prompt": "A 30-second original Hindi romantic acoustic pop song, expressive female lead vocal clearly singing the supplied Hindi lyrics, warm Indian melodic phrasing, gentle guitar, soft tabla, polished studio mix. Do not imitate any known singer.",
    "lyrics": lyrics,
    "duration": 30
}

print("Submitting one test song to Free.ai MiniMax-Music3...")
r = requests.post(f"{BASE}/v1/music/generate/", headers=headers, json=payload, timeout=240)
print("HTTP:", r.status_code)
try:
    data = r.json()
except Exception:
    print("Non-JSON response:", r.text[:1500])
    sys.exit(1)
(OUT / "response.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
if not r.ok:
    print("API error:", json.dumps(data, ensure_ascii=False)[:2500])
    sys.exit(1)

def find_urls(obj):
    found = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and k.lower() in {"audio_url","output_url","download_url","file_url","url"} and v.startswith("http"):
                found.append(v)
            found.extend(find_urls(v))
    elif isinstance(obj, list):
        for v in obj:
            found.extend(find_urls(v))
    return found

urls = list(dict.fromkeys(find_urls(data)))
job_id = data.get("job_id") if isinstance(data, dict) else None
if not urls and job_id:
    print("Async job:", job_id, "- polling status")
    for i in range(60):
        time.sleep(20)
        s = requests.get(f"{BASE}/v1/status/{job_id}/", headers=headers, timeout=60)
        try:
            status = s.json()
        except Exception:
            print("Status response not JSON:", s.text[:1000])
            break
        (OUT / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
        urls = list(dict.fromkeys(find_urls(status)))
        state = str(status.get("status","")).lower()
        print("Poll", i+1, "status:", state or "unknown")
        if urls or state in {"failed","error","cancelled"}:
            break

if not urls:
    print("No audio URL field found. Response saved for schema inspection.")
    print(json.dumps(data, ensure_ascii=False)[:2500])
    sys.exit(1)

audio_url = urls[0]
print("Audio URL found; downloading test output.")
a = requests.get(audio_url, timeout=240)
a.raise_for_status()
suffix = ".wav" if "wav" in a.headers.get("content-type","").lower() else ".mp3"
(OUT / ("test_song" + suffix)).write_bytes(a.content)
if len(a.content) < 10000:
    print("Audio file unexpectedly small:", len(a.content))
    sys.exit(1)
print("TEST SONG READY:", len(a.content), "bytes")
