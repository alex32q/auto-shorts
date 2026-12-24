import json, os, re, shutil, sys, time
from pathlib import Path
import requests
from gradio_client import Client

SPACE = "ACE-Music/Ace-Step-v1.5"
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

CAPTION = (
    "Classic Hindi romantic film song, expressive solo female lead singer "
    "clearly singing the supplied Hindi lyrics, warm natural female playback "
    "vocals, emotional longing, memorable melodic refrain, lush orchestral "
    "strings, piano, acoustic guitar, gentle tabla and dholak, cinematic "
    "arrangement with instrumental intro, interlude and outro. Female vocals "
    "must be audible throughout; not instrumental-only."
)
DURATION_SECONDS = 300

def save_json(name, data):
    (OUT / name).write_text(
        json.dumps(data, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8"
    )

def norm(value):
    return "".join(ch.lower() for ch in str(value) if ch.isalnum())

def value_for(param):
    name = param.get("parameter_name") or param.get("label") or ""
    n = norm(name)
    if "lyrics" in n:
        return LYRICS
    if "caption" in n or n in ("prompt", "description"):
        return CAPTION
    if "vocallanguage" in n:
        return "hi"
    if "audioduration" in n or n == "duration":
        return DURATION_SECONDS
    if "tasktype" in n:
        return "text2music"
    if "instrumental" in n:
        return False
    if "batchsize" in n:
        return 1
    if "inferencesteps" in n or n in ("inferstep", "steps"):
        return 8
    if "configpath" in n or n in ("model", "modelname", "ditmodel"):
        return "acestep-v15-xl-turbo"
    if "audioformat" in n:
        return "mp3"
    if "randomseed" in n:
        return True
    if n == "seed":
        return -1
    if "referenceaudio" in n or "srcaudio" in n or "upload" in n:
        return None
    if "audio_code" in n or "instruction" in n:
        return ""
    if param.get("parameter_has_default", False):
        return param.get("parameter_default")
    # Only fill otherwise-required values when their schema makes the type clear.
    typ = (param.get("python_type") or {}).get("type", "")
    comp = (param.get("component") or "").lower()
    if "bool" in typ or comp == "checkbox":
        return False
    if "int" in typ or "float" in typ or comp in ("slider", "number"):
        return 0
    if "str" in typ or comp in ("textbox", "dropdown", "radio"):
        enum = (param.get("python_type") or {}).get("enum") or []
        return enum[0] if enum else ""
    if comp in ("audio", "file", "uploadbutton"):
        return None
    raise RuntimeError(
        "Cannot safely fill required API input: " +
        str(param.get("parameter_name") or param.get("label")) +
        " (" + str(param.get("component")) + ")"
    )

def flatten(x):
    if isinstance(x, (list, tuple)):
        for item in x:
            yield from flatten(item)
    else:
        yield x

def find_audio(result):
    for item in flatten(result):
        if isinstance(item, dict):
            for key in ("path", "url", "name"):
                val = item.get(key)
                if val:
                    return val
        elif isinstance(item, str):
            low = item.lower()
            if low.endswith((".mp3", ".wav", ".flac", ".ogg")) or low.startswith("http"):
                return item
    return None

token = os.environ.get("HF_TOKEN", "").strip()
if not token:
    raise RuntimeError("HF_TOKEN secret is missing. Add it in GitHub Actions secrets.")

print("Connecting to official ACE-Step Gradio Space...")
client = Client(SPACE, hf_token=token, verbose=False)
api = client.view_api(return_format="dict", print_info=False)
save_json("api_schema.json", api)

candidates = []
for api_name, info in (api.get("named_endpoints") or {}).items():
    params = info.get("parameters") or []
    labels = [norm(p.get("parameter_name") or p.get("label") or "") for p in params]
    returns = [str(r.get("component", "")).lower() for r in info.get("returns") or []]
    has_lyrics = any("lyrics" in x for x in labels)
    has_caption = any("caption" in x or x in ("prompt", "description") for x in labels)
    has_duration = any("duration" in x for x in labels)
    has_audio_output = any("audio" in x for x in returns) or any("file" in x for x in returns)
    if has_lyrics and has_caption and has_duration and has_audio_output:
        candidates.append((api_name, info))

if len(candidates) != 1:
    summary = {
        "matching_endpoint_count": len(candidates),
        "available_named_endpoints": {
            k: [p.get("parameter_name") or p.get("label") for p in (v.get("parameters") or [])]
            for k, v in (api.get("named_endpoints") or {}).items()
        }
    }
    save_json("endpoint_discovery.json", summary)
    raise RuntimeError(
        "Could not identify exactly one text-to-music endpoint safely. "
        "See endpoint_discovery.json in the workflow artifact."
    )

api_name, info = candidates[0]
print("Discovered generation endpoint:", api_name)
params = info.get("parameters") or []
kwargs = {}
for p in params:
    key = p.get("parameter_name")
    if not key:
        continue
    kwargs[key] = value_for(p)
save_json("selected_request_summary.json", {
    "api_name": api_name,
    "parameter_names": list(kwargs.keys()),
    "duration_seconds": DURATION_SECONDS,
    "vocal_language": "hi",
    "instrumental": False
})

print("Submitting 5-minute Hindi female-vocal test (no YouTube upload)...")
result = client.predict(api_name=api_name, **kwargs)
save_json("generation_response.json", result)
audio = find_audio(result)
if not audio:
    raise RuntimeError(
        "Generation returned, but no audio file was identified. "
        "See generation_response.json in the artifact."
    )

out_file = OUT / "suron_female_5min_test.mp3"
if isinstance(audio, str) and audio.startswith(("http://", "https://")):
    response = requests.get(audio, headers={"Authorization": f"Bearer {token}"}, timeout=240)
    response.raise_for_status()
    out_file.write_bytes(response.content)
else:
    source = Path(str(audio))
    if not source.exists():
        raise RuntimeError(f"Gradio returned an audio path that is not present: {audio}")
    shutil.copy2(source, out_file)

if out_file.stat().st_size < 100_000:
    raise RuntimeError(f"Audio file unexpectedly small: {out_file.stat().st_size} bytes")
print("AUDIO FILE READY:", out_file, out_file.stat().st_size, "bytes")
print("File generation verified. Vocal quality still requires listening.")
