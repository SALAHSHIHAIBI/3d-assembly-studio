"""Build the narrated presentation: build/presentation.html, one self-contained file.

Animated slides (title, what you're building, parts, one per step, how to use it if steps.yaml
has `usage:`, done). Each step plays its own
clip from animation.mp4 while the narration plays, highlighting words as they're spoken, then
moves on by itself. Narration: the recorded voice from `asm narrate` (embedded MP3s, sounds the
same everywhere) when it exists, else the browser's own voices. The wording is in narration.py.
"""
import base64
import json

from common import ROOT, read_json
from instructions import _img
from narration import flat, script, up_to_date
from slides import trimmed

TEMPLATE = ROOT / "viewer" / "presentation.html"


def _data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def build_presentation(project):
    resolved = read_json(project.resolved_json)
    parts = {p["id"]: p for p in read_json(project.parts_json)["parts"]}
    families = sorted(read_json(project.parts_dir / "index.json"), key=lambda f: (f["kind"] == "fastener", f["name"]))
    fam_of = {pid: f for f in families for pid in f["ids"]}
    timing_file = project.build / "animation_steps.json"
    clips = {s["index"]: s for s in read_json(timing_file)["steps"]} if timing_file.exists() else {}
    video = project.build / "animation.mp4"
    thumbs = project.build / "slides"
    thumbs.mkdir(parents=True, exist_ok=True)
    thumb = lambda f: _img(trimmed(project.parts_dir / f["image"], thumbs), 360)  # noqa: E731

    title, steps = resolved["title"], resolved["steps"]
    sc = script(resolved, len(parts), families)

    # Recorded narration, if `asm narrate` has run for the current script
    audio, voice_name = {}, ""
    narration = project.build / "narration.json"
    if narration.exists():
        man = read_json(narration)
        items = flat(sc)
        if up_to_date(items, man["items"]):
            audio = {i["key"]: {"src": _data_uri(project.build / man["items"][i["key"]]["file"], "audio/mpeg"),
                                "dur": man["items"][i["key"]]["dur"]} for i in items}
            voice_name = man["voice"]
        else:
            print("  (narration is out of date with the steps: run `asm narrate` to re-record; using the browser's voice)")

    step_data = []
    for s in steps:
        counts = {}
        for pid in s["parts"]:
            f = fam_of.get(pid)
            key = f["name"] if f else parts[pid]["name"]
            if key not in counts:
                counts[key] = {"name": key, "count": 0, "img": thumb(f) if f else ""}
            counts[key]["count"] += 1
        cam = s.get("camera") or resolved["camera"]
        step_data.append({
            "index": s["index"], "title": s["title"], "text": s["text"], "note": s["note"], "tools": s["tools"],
            "parts": list(counts.values()),
            "img": _img(project.steps_dir / f"step_{s['index']:02d}.png"),
            "clip": clips.get(s["index"]),
            "underside": cam.get("elevation", 25) < 0,
        })

    usage = resolved.get("usage")
    if usage:
        img = project.build / "overview" / "usage.png"
        usage = {**usage, "img": _img(img if img.exists() else project.build / "overview" / "assembled.png")}
    data = {
        "title": title,
        "credit": resolved.get("credit", ""),
        "stats": {"steps": len(steps), "parts": len(parts), "types": len(families)},
        "tools": sorted({t for s in steps for t in s["tools"]}),
        "assembled": _img(project.build / "overview" / "assembled.png"),
        "exploded": _img(project.build / "overview" / "exploded.png"),
        "families": [{"name": f["name"], "count": f["count"], "kind": f["kind"], "img": thumb(f)} for f in families],
        "steps": step_data,
        "usage": usage,
        "video": _data_uri(video, "video/mp4") if video.exists() else "",
        "script": {**sc, "steps": {str(k): v for k, v in sc["steps"].items()}},
        "audio": audio,
        "voiceName": voice_name,
    }
    payload = json.dumps(data).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("/*__DATA__*/", f"window.ASM = {payload};").replace("__TITLE__", _esc(title))
    out = project.build / "presentation.html"
    out.write_text(html, encoding="utf-8")
    voice = f"recorded voice: {voice_name}" if audio else "browser voice"
    print(f"Wrote presentation.html ({out.stat().st_size / 1e6:.1f} MB, {len(steps) + 4 + bool(usage)} slides, {voice})")
    return out


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
