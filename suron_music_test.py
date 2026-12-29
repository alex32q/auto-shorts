import json, os, re, shutil, sys, time
from pathlib import Path
import requests
from gradio_client import Client

SPACE = "ACE-Music/Ace-Step-v1.5"
OUT = Path("music_test")
OUT.mkdir(exist_ok=True)

def load_queued_lyrics():
    import csv
    queue = Path("suron_queue/songs.csv")
    lyrics_dir = Path("suron_queue/lyrics").resolve()
    with queue.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        if (row.get("rights_confirmed") or "").strip().lower() not in {"yes", "true", "1", "confirmed"}:
            continue
        if not (row.get("license_note") or "").strip():
            continue
        title = (row.get("song_title") or "").strip()
        filename = (row.get("lyrics_file") or "").strip()
        if not title or not filename:
            continue
        lyric_path = (lyrics_dir / filename).resolve()
        if lyrics_dir not in lyric_path.parents or not lyric_path.is_file():
            continue
        lyrics = lyric_path.read_text(encoding="utf-8-sig").strip()
        if len(lyrics) < 100:
            raise RuntimeError(f"Lyrics file is too short: {lyric_path}")
        print("Using queued original song:", title)
        return title, lyrics
    raise RuntimeError("No authorized song with a valid lyrics file found in suron_queue/songs.csv.")

SONG_TITLE, LYRICS = load_queued_lyrics()

CAPTION = (
    "Original Hindi romantic song, expressive solo female lead singer "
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
    # Gradio dropdowns may expose their allowed values in the UI config rather
    # than the Python type schema. Never submit an empty value to a constrained dropdown.
    comp = (param.get("component") or "").lower()
    choices = param.get("choices") or []
    choice_values = []
    for choice in choices:
        if isinstance(choice, (list, tuple)) and len(choice) >= 2:
            choice_values.append(choice[1])
        elif isinstance(choice, dict):
            choice_values.append(choice.get("value", choice.get("label")))
        else:
            choice_values.append(choice)
    choice_values = [v for v in choice_values if v is not None]
    default = param.get("parameter_default")
    if param.get("parameter_has_default", False) and default not in ("", None):
        if not choice_values or default in choice_values:
            return default
    if comp == "dropdown" and choice_values:
        # Prefer an explicit vocal track for the female-vocal test.
        if "vocals" in choice_values:
            return "vocals"
        return choice_values[0]
    # Only fill otherwise-required values when their schema makes the type clear.
    typ = (param.get("python_type") or {}).get("type", "")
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
client = Client(SPACE, token=token, verbose=False)
api = client.view_api(return_format="dict", print_info=False)
save_json("api_schema.json", api)

# The Space exposes one large wrapper endpoint with generic param_N names.
# Recover each parameter's real UI label from Gradio's /config dependency inputs.
space_url = "https://ace-music-ace-step-v1-5.hf.space"
config_response = requests.get(
    space_url + "/config",
    headers={"Authorization": f"Bearer {token}"},
    timeout=60
)
config_response.raise_for_status()
gradio_config = config_response.json()
components = {
    item.get("id"): item
    for item in gradio_config.get("components", [])
    if isinstance(item, dict) and item.get("id") is not None
}
deps = gradio_config.get("dependencies", [])
generation_dep = next(
    (d for d in deps if str(d.get("api_name", "")).lstrip("/") == "generation_wrapper"),
    None
)
if not generation_dep:
    save_json("generation_config_debug.json", {
        "dependency_api_names": [d.get("api_name") for d in deps]
    })
    raise RuntimeError("Could not map /generation_wrapper inputs from Gradio /config.")

api_name = "/generation_wrapper"
info = (api.get("named_endpoints") or {}).get(api_name)
if not info:
    raise RuntimeError("Gradio API schema does not contain /generation_wrapper.")
params = info.get("parameters") or []
input_ids = generation_dep.get("inputs") or []
# Gradio dependency inputs can include internal State components which are
# not exposed as callable API parameters. Exclude those before positional mapping.
visible_input_ids = [
    component_id for component_id in input_ids
    if (components.get(component_id, {}).get("type") or "").lower() != "state"
]
if len(params) != len(visible_input_ids):
    save_json("generation_config_debug.json", {
        "api_parameter_count": len(params),
        "config_input_count": len(input_ids),
        "non_state_input_count": len(visible_input_ids),
        "inputs": [
            {
                "id": component_id,
                "type": components.get(component_id, {}).get("type"),
                "label": (components.get(component_id, {}).get("props") or {}).get("label"),
                "info": (components.get(component_id, {}).get("props") or {}).get("info")
            }
            for component_id in input_ids
        ],
        "api_parameters": [
            {
                "name": p.get("parameter_name"),
                "label": p.get("label"),
                "component": p.get("component")
            }
            for p in params
        ]
    })
    raise RuntimeError(
        "Could not align API parameters after excluding Gradio State inputs; "
        "see generation_config_debug.json."
    )

kwargs = {}
mapping = []
for index, (p, component_id) in enumerate(zip(params, visible_input_ids)):
    component = components.get(component_id, {})
    props = component.get("props") or {}
    label = props.get("label") or props.get("info") or p.get("parameter_name") or f"input_{index}"
    enriched = dict(p)
    enriched["parameter_name"] = label
    enriched["label"] = label
    enriched["component"] = component.get("type") or p.get("component")
    enriched["choices"] = props.get("choices") or props.get("options") or []
    if "value" in props and not enriched.get("parameter_has_default"):
        enriched["parameter_has_default"] = True
        enriched["parameter_default"] = props.get("value")
    key = p.get("parameter_name") or p.get("label")
    if not key:
        raise RuntimeError(f"Missing Gradio API parameter name at position {index}.")
    kwargs[key] = value_for(enriched)
    mapping.append({
        "position": index,
        "api_parameter": key,
        "ui_label": label,
        "component_type": component.get("type"),
        "selected_value": kwargs[key] if not isinstance(kwargs[key], str) else (
            "[lyrics]" if "lyric" in norm(label) else
            "[caption]" if "caption" in norm(label) else kwargs[key]
        )
    })

save_json("generation_input_mapping.json", mapping)
print("Using verified generation endpoint:", api_name)
print("Mapped", len(kwargs), "inputs from Gradio component labels.")
save_json("selected_request_summary.json", {
    "api_name": api_name,
    "parameter_names": list(kwargs.keys()),
    "duration_seconds": DURATION_SECONDS,
    "vocal_language": "hi",
    "instrumental": False
})

print(f"Submitting 5-minute Hindi female-vocal test for: {SONG_TITLE} (no YouTube upload)...")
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
