"""The operation slideshow: build/operation.html, one self-contained page showing what a machine
does, with the real 3D model (build/model.glb) running live in the browser (three.js) and the
recorded narration. Same look as presentation.html. Nothing is rendered ahead of time.

The machine's motion is written in projects/<name>/operation.yaml (units mm, Z up, CAD coordinates):

    title: Sorting Cell
    kicker: How it works                       # small line above the title
    camera: {target: [x, y, z], azimuth: 28, elevation: 20, distance: 3300}   # default view
    actors:                                    # groups of parts that move, driven by one number
      carriage: {move: [0, 1, 0], parts: [...]}                 # value = mm along the axis
      lift: {move: [0, 0, -1], parent: carriage, parts: [...],  # rides on another actor
             rod: {top: [x, y, z], radius: 5}}                   # a piston rod drawn as it extends
      door: {turn: {axis: [0, 0, 1], pivot: [x, y, z]}, parts: [...]}   # value = degrees
    lamps: {green: {parts: [...], color: "#38e06a"}, ...}     # lit/unlit (tower light)
    sensors: {photo: {from: [..], to: [..], color: "#f00", ring: 0}, ...}   # beam shown when fired
    belt: {from: -445, to: 445, y: -120, z: 971.5, width: 92, speed: 160}  # moving belt marks (x axis)
    chain: {...}                               # a cable chain that rolls with an actor (see operation.yaml)
    hmi: {at: [x, y, z], size: [w, h]}         # touch-panel screen (faces -Y) showing status + counts
    workpiece: {size: [l, w, h], kinds: {good: {color, tag, bin}, ...}}
    bins: {accept: {carriage: 190, x: 255, y: 70, floor: 878}, ...}   # where each bin is, and its pile
    phases:                                    # reusable sequences (e.g. one part's whole trip)
      cycle: {length: 6.85, actions: [...]}    # length = when the next one may start
    slides:
      - kind: title | scene (default) | done
        id: infeed
        title: The part arrives
        say: "Narration. One or more sentences."        # recorded with the Piper voice
        points: [{text: "...", at: 4.5, color: "#hex"}]  # side list, each lit at its time
        timeline:                              # what happens, in seconds from the start of the slide
          - {cycle: good}                      # a phase (fills {p} {kind} {tag} {bin} {drop_z} ...)
          - {cycle: bad, at: 3}                # ... at a given time (default: after the previous one)
          - {t: 1, carriage: 190, dur: 1.2, ease: inout}   # actor to a value
          - {t: 0, piece: P1, kind: good, pos: [x, y, z]}  # workpiece (pos = bottom centre)
          - {t: 1, piece: P1, pos: [x, y, z], dur: 2, ease: linear}
          - {t: 2, grip: P1, to: lift}  /  {t: 3, release: P1, pos: [..], dur: 0.4}
          - {t: 1, belt: on|off}   {t: 1, sense: photo, dur: 0.9}   {t: 1, count: accept}
          - {t: 1, tag: P1, text: Good, dur: 3}   {t: 1, label: "Text", at: part_id | [x, y, z], dur: 3}
          - {t: 1, hl: [part ids or actor names], dur: 2}   {t: 1, lamp: red|off, blink: true}
          - {t: 1, hmi: "GUARD OPEN"}   {t: 3, halt: 6}   (the machine freezes for 6 s: phases pause)
        window: [from, to]                     # play only this part of the timeline
        speed: 0.5                             # slow motion
        loop: true                             # repeat while the narration lasts
        camera: {...}                          # this slide's view;  orbit: 4  (slow drift, degrees)
        poster: 6.5                            # timeline time shown while paused (default: the end)
        sub: "..."                             # title/done slides: the line under the title
        stock: {accept: 2}                     # parts already in the bins
"""
import base64
import json
import re

import yaml

from common import ROOT, read_json, write_json
from narration import sentences, speech
from presentation import _data_uri

TEMPLATE = ROOT / "viewer" / "operation.html"


def operation_yaml(project):
    return project.dir / "operation.yaml"


def resolve_operation(project):
    """operation.yaml -> build/operation.json (flat, timed actions per slide, plus the narration lines)."""
    src = operation_yaml(project)
    if not src.exists():
        raise SystemExit(f"No {src.relative_to(ROOT)}: write the machine's motion script first "
                         "(format at the top of pipeline/operation.py).")
    op = yaml.safe_load(src.read_text(encoding="utf-8"))
    parts = {p["id"]: p for p in read_json(project.parts_json)["parts"]}
    problems = []

    def check_ids(ids, where):
        for pid in ids:
            if pid not in parts and pid not in op.get("actors", {}):
                problems.append(f"{where}: unknown part '{pid}'")

    for name, a in op.get("actors", {}).items():
        check_ids(a["parts"], f"actor {name}")
    for name, lamp in op.get("lamps", {}).items():
        check_ids(lamp["parts"], f"lamp {name}")
    check_ids(op.get("chain", {}).get("hide", []), "chain")

    kinds = op["workpiece"]["kinds"]
    bins = op.get("bins", {})
    used_parts = set()
    slides, narration = [], []
    for i, sl in enumerate(op["slides"]):
        kind = sl.get("kind", "scene")
        sid = sl.get("id") or kind
        stack = {b: int((sl.get("stock") or {}).get(b, 0)) for b in bins}
        actions, n_piece, cursor = [], 0, 0.0
        # parts already in the bins
        for b, n in stack.items():
            k = next((k for k, v in kinds.items() if v.get("bin") == b), next(iter(kinds)))
            for j in range(n):
                n_piece += 1
                actions.append({"t": 0, "piece": f"S{n_piece}", "kind": k,
                                "pos": [bins[b]["x"], bins[b]["y"], bins[b]["floor"] + j * op["workpiece"]["size"][2]]})
        for entry in sl.get("timeline", []):
            phase = next((k for k in entry if k in op.get("phases", {})), None)
            if phase:
                ph = op["phases"][phase]
                start = float(entry.get("at", cursor))
                n_piece += 1
                k = entry[phase]
                b = kinds[k].get("bin")
                vals = {"p": f"P{n_piece}", "kind": k, "tag": kinds[k].get("tag", k)}
                if b:
                    vals.update(bin=bins[b]["carriage"], bin_name=b, bin_x=bins[b]["x"], bin_y=bins[b]["y"],
                                drop_z=bins[b]["floor"] + stack[b] * op["workpiece"]["size"][2])
                    stack[b] += 1
                for a in ph["actions"]:
                    a = _fill(a, vals)
                    a["t"] = round(start + float(a.get("t", 0)), 4)
                    a["m"] = 1          # machine action: freezes during a halt
                    actions.append(a)
                cursor = start + float(ph.get("length", max(float(a.get("t", 0)) + float(a.get("dur", 0))
                                                                for a in ph["actions"])))
            else:
                a = dict(entry)
                a["t"] = float(a.get("t", 0))
                if "hl" in a:
                    check_ids(a["hl"], f"slide {sid}")
                    a["hl"] = [x for pid in a["hl"] for x in (op["actors"][pid]["parts"] if pid in op.get("actors", {}) else [pid])]
                    used_parts.update(a["hl"])
                if isinstance(a.get("at"), str):
                    check_ids([a["at"]], f"slide {sid}")
                    used_parts.add(a["at"])
                actions.append(a)
        actions.sort(key=lambda a: a["t"])
        halts = sorted([a["t"], float(a["halt"])] for a in actions if "halt" in a)

        def real(t):        # machine time -> slide time, given the halts
            for h0, d in halts:
                if t >= h0:
                    t += d
            return t

        end = max([real(a["t"] + float(a.get("dur", 0))) if a.get("m") else a["t"] + float(a.get("dur", 0))
                   for a in actions] + [0.0])
        window = sl.get("window") or [0, round(end + 0.6, 3)]

        lines = []
        for j, text in enumerate(sentences(sl.get("say", ""))):
            item = {"key": f"{sid}.{j}", "say": speech(text), "show": text}
            lines.append(item)
            narration.append(item)
        slides.append({
            "kind": kind, "id": sid, "title": sl.get("title", ""), "sub": sl.get("sub", ""), "lines": lines,
            "poster": sl.get("poster"),
            "points": sl.get("points", []), "actions": actions, "halts": halts,
            "window": window, "speed": float(sl.get("speed", 1)), "loop": bool(sl.get("loop", False)),
            "camera": {**op["camera"], **(sl.get("camera") or {})}, "orbit": float(sl.get("orbit", 0)),
            "lamp": sl.get("lamp", "green"), "hmi": sl.get("hmi", "RUNNING"),
            "stock": {b: int((sl.get("stock") or {}).get(b, 0)) for b in bins},
        })

    for group in ("actors", "lamps"):
        for a in op.get(group, {}).values():
            used_parts.update(a["parts"])
    centers = {pid: parts[pid]["center"] for pid in used_parts if pid in parts}
    out = {
        "title": op["title"], "kicker": op.get("kicker", "How it works"),
        "machine": {k: op.get(k) for k in ("actors", "lamps", "sensors", "belt", "chain", "hmi", "workpiece", "bins")},
        "centers": centers, "slides": slides, "narration": narration, "problems": problems,
    }
    write_json(project.build / "operation.json", out)
    for p in problems:
        print("  problem:", p)
    return out


def _fill(obj, vals):
    """Fill "{name}" placeholders; a string that is just one placeholder takes the value's own type."""
    if isinstance(obj, dict):
        return {k: _fill(v, vals) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_fill(v, vals) for v in obj]
    if isinstance(obj, str):
        m = re.fullmatch(r"\{(\w+)\}", obj)
        if m and m.group(1) in vals:
            return vals[m.group(1)]
        return re.sub(r"\{(\w+)\}", lambda m: str(vals.get(m.group(1), m.group(0))), obj)
    return obj


def build_operation(project):
    data = read_json(project.build / "operation.json")
    audio, voice_name = {}, ""
    man_file = project.build / "operation_narration.json"
    if man_file.exists():
        man = read_json(man_file)
        items = data["narration"]
        if all(i["key"] in man["items"] and man["items"][i["key"]]["say"] == i["say"] for i in items):
            audio = {i["key"]: {"src": _data_uri(project.build / man["items"][i["key"]]["file"], "audio/mpeg"),
                                "dur": man["items"][i["key"]]["dur"]} for i in items}
            voice_name = man["voice"]
        else:
            print("  (operation narration is out of date: run `asm operation` again; using the browser's voice)")
    payload = {k: v for k, v in data.items() if k not in ("narration", "problems")}
    payload.update(audio=audio, voiceName=voice_name,
                   glb=base64.b64encode(project.model_glb.read_bytes()).decode("ascii"))
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("/*__DATA__*/", f"window.OP = {json.dumps(payload).replace('</', '<' + chr(92) + '/')};")
    html = html.replace("__TITLE__", _esc(data["title"]))
    out = project.build / "operation.html"
    out.write_text(html, encoding="utf-8")
    voice = f"recorded voice: {voice_name}" if audio else "browser voice"
    print(f"Wrote operation.html ({out.stat().st_size / 1e6:.1f} MB, {len(data['slides'])} slides, {voice})")
    return out


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
