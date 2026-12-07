
import os
import time
import random
import requests
from pathlib import Path

KEY = os.environ["AGNES_API_KEY"]
MODEL = "agnes-video-2.5-flash"
BASE = "https://apihub.agnes-ai.com"
OUT = Path("output")
OUT.mkdir(exist_ok=True)

STORIES = [
    "A realistic anthropomorphic lion wearing a black jacket walks through a lush Indian forest and helps a lost baby deer. Natural walking, expressive face, detailed fur, cinematic camera movement, realistic 3D animation.",
    "A realistic monkey wearing a red scarf returns a farmer's lost mango basket in an Indian village. Natural body movement, expressive gestures, detailed fur, cinematic realistic 3D animation.",
    "A friendly elephant wearing a blue waistcoat rescues a small puppy during gentle rain in a green forest. Realistic skin, natural movement, cinematic lighting, realistic 3D animation.",
    "A brave tiger wearing a brown vest guides two ducklings to their mother beside a forest pond. Natural walking, detailed fur, expressive face, cinematic realistic 3D animation."
]

def api(method, url, **kwargs):
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {KEY}"
    headers["Content-Type"] = "application/json"
    r = requests.request(method, url, headers=headers, timeout=90, **kwargs)
    r.raise_for_status()
    return r.json()

def main():
    prompt = random.choice(STORIES)

    job = api("POST", BASE + "/v1/videos", json={
        "model": MODEL,
        "prompt": prompt,
        "mode": "text",
        "seconds": "8",
        "size": "720P",
        "aspect_ratio": "9:16"
    })

    video_id = job.get("video_id") or job.get("id")
    if not video_id:
        raise RuntimeError(f"No video ID returned: {job}")

    print("Video generation started:", video_id)

    for attempt in range(60):
        time.sleep(20)
        result = api("GET", BASE + "/agnesapi", params={
            "video_id": video_id,
            "model_name": MODEL
        })

        status = result.get("status", "").lower()
        print("Status:", status)

        if status == "completed":
            url = result.get("url") or result.get("video_url")
            if not url:
                raise RuntimeError(f"Video URL missing: {result}")

            r = requests.get(url, timeout=180)
            r.raise_for_status()
            path = OUT / "animal_story.mp4"
            path.write_bytes(r.content)
            print("VIDEO READY:", path)
            return

        if status == "failed":
            raise RuntimeError(result.get("error", "Video generation failed"))

    raise TimeoutError("Video generation took too long")

if __name__ == "__main__":
    main()
