import json, sys, time
from pathlib import Path
from urllib.parse import urljoin
import requests

BASE = "https://ace-music-ace-step-v1-5.hf.space"
OUT = Path("music_test")
OUT.mkdir(exist_ok=True)
LYRICS = """[Intro]
हे हे हे, आ हां हां हां

[मुखड़ा]
मेरे महबूब क़यामत होगी
आज रुसवा तेरी गलियों में मोहब्बत होगी
मेरी नज़रें तो गिला करती हैं
तेरे दिल को भी सनम तुझसे शिकायत होगी
मेरे महबूब

[अंतरा 1]
तेरी गली मैं आता सनम
नगमा वफ़ा का गाता सनम
तुझसे सुना ना जाता सनम
फिर आज इधर आया हूँ मगर
ये कहने मैं दीवाना
ख़त्म बस आज ये वहशत होगी
आज रुसवा तेरी गलियों में मोहब्बत होगी
मेरे महबूब

[अंतरा 2]
मेरी तरह तू आहें भरे
तू भी किसी से प्यार करे
और रहे वो तुझसे परे
तूने ओ सनम ढायें हैं सितम
तो ये तू भूल न जाना
के ना तुझपे भी इनायत होगी
आज रुसवा तेरी गलियों में मोहब्बत होगी

[मुखड़ा दोहराव]
मेरे महबूब क़यामत होगी
आज रुसवा तेरी गलियों में मोहब्बत होगी
मेरी नज़रें तो गिला करती हैं
तेरे दिल को भी सनम तुझसे शिकायत होगी
मेरे महबूब"""

payload = {
    "caption": "A full-length classic 1990s Hindi Bollywood romantic film song, expressive solo FEMALE lead singer clearly singing every Hindi lyric, rich warm female playback vocals, emotional longing and dramatic melodic phrasing, lush orchestral strings, piano, acoustic guitar, gentle tabla and dholak, memorable melodic refrain, cinematic arrangement with instrumental intro, interlude and outro. No male vocals, no spoken narration, no instrumental-only output.",
    "lyrics": LYRICS,
    "vocal_language": "hi",
    "audio_duration": 300,
    "audio_format": "mp3",
    "thinking": True,
    "use_format": True,
    "model": "acestep-v15-turbo",
    "inference_steps": 8,
    "batch_size": 1
}

def save_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

print("Checking official ACE-Step hosted API...")
h = requests.get(BASE + "/health", timeout=45)
print("Health HTTP:", h.status_code, h.text[:500])
h.raise_for_status()

print("Submitting 5-minute Hindi female-vocal song test (no YouTube upload)...")
r = requests.post(BASE + "/v1/music/generate", json=payload, timeout=180)
print("Submit HTTP:", r.status_code, r.text[:1500])
r.raise_for_status()
job = r.json()
save_json("submitted_job.json", job)
job_id = job.get("job_id")
if not job_id:
    raise RuntimeError("API did not return job_id: " + json.dumps(job, ensure_ascii=False)[:1500])

audio_path = None
for i in range(150):
    time.sleep(10)
    s = requests.get(f"{BASE}/v1/jobs/{job_id}", timeout=60)
    print(f"Poll {i+1}: HTTP {s.status_code}")
    s.raise_for_status()
    status = s.json()
    save_json("latest_status.json", status)
    state = str(status.get("status", "unknown")).lower()
    print("Status:", state, "Queue:", status.get("queue_position"), "ETA:", status.get("eta_seconds"))
    if state == "succeeded":
        result = status.get("result") or {}
        audio_path = result.get("first_audio_path")
        if not audio_path:
            paths = result.get("audio_paths") or []
            audio_path = paths[0] if paths else None
        if not audio_path:
            raise RuntimeError("Job succeeded but no audio path: " + json.dumps(result, ensure_ascii=False)[:1500])
        break
    if state in {"failed", "error", "cancelled", "canceled"}:
        raise RuntimeError("ACE-Step generation failed: " + json.dumps(status, ensure_ascii=False)[:2000])
else:
    raise TimeoutError("Generation did not finish within 25 minutes; latest status saved.")

audio_url = audio_path if str(audio_path).startswith("http") else urljoin(BASE, str(audio_path))
print("Downloading:", audio_url)
a = requests.get(audio_url, timeout=240)
a.raise_for_status()
out_file = OUT / "suron_female_5min_test.mp3"
out_file.write_bytes(a.content)
if len(a.content) < 100_000:
    raise RuntimeError(f"Audio file unexpectedly small: {len(a.content)} bytes")
print("AUDIO READY:", out_file, len(a.content), "bytes")
print("NOTE: File existence is verified; singing/vocal quality still needs listening.")
