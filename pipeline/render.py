"""Blender (bpy) renderer. Runs in its own process:

    python pipeline/render.py <project> [--only parts|steps|anim|overview|video] [--quality draft|high]

Outputs in projects/<name>/build/:
    parts/<family>.png, parts/<family>_ctx.png, parts/sheet.png, parts/index.json
    steps/step_NN.png, steps/sheet.png
    overview/assembled.png, overview/exploded.png
    animation.mp4
    video.mp4 (only with --only video: never part of a normal render or build)
"""
import argparse
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy  # noqa: E402  (must come before bmesh/mathutils)
import bmesh  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from common import Project, font, read_json, wrap, write_json  # noqa: E402

ACCENT = (1.0, 0.42, 0.0)
GHOST = (0.86, 0.87, 0.89)
MM = 0.001
QUALITY = "draft"  # set from the command line; passed on to the video's slice processes


# ---------------------------------------------------------------- scene setup

def setup_scene(project, quality):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(project.model_glb))
    scene = bpy.context.scene
    objs = {o.name: o for o in scene.objects if o.type == "MESH"}
    for o in scene.objects:  # flatten any importer-created parents, keeping world placement
        if o.parent:
            mw = o.matrix_world.copy()
            o.parent = None
            o.matrix_world = mw
    for o in objs.values():
        o["rest"] = list(o.location)
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
    for o in list(scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o)

    world = bpy.data.worlds.new("World")
    scene.world = world
    world.color = (1, 1, 1)
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = False

    cpu_only = os.environ.get("ASM_RENDER") == "cycles"  # e.g. in Docker: no GPU for Workbench
    if quality == "high" or cpu_only:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 64 if quality == "high" else 16
        scene.cycles.use_denoising = True
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for dev in ("METAL", "OPTIX", "CUDA", "HIP"):
                try:
                    prefs.compute_device_type = dev
                    prefs.get_devices()
                    for d in prefs.devices:
                        d.use = True
                    scene.cycles.device = "GPU"
                    break
                except TypeError:
                    continue
        except Exception:  # noqa: BLE001
            scene.cycles.device = "CPU"
        world.use_nodes = True
        bg = world.node_tree.nodes["Background"]
        bg.inputs[0].default_value = (1, 1, 1, 1)
        bg.inputs[1].default_value = 0.9
        sun = bpy.data.lights.new("Sun", "SUN")
        sun.energy = 3.0
        sun_obj = bpy.data.objects.new("Sun", sun)
        sun_obj.rotation_euler = (math.radians(40), math.radians(10), math.radians(30))
        scene.collection.objects.link(sun_obj)
        scene.render.use_freestyle = True
        scene.render.line_thickness = 1.1
        mat = bpy.data.materials.new("ObjectColor")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        bsdf.inputs["Roughness"].default_value = 0.45
        attr = nt.nodes.new("ShaderNodeObjectInfo")
        nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
        if "Alpha" in attr.outputs:   # see-through parts (object colour alpha)
            nt.links.new(attr.outputs["Alpha"], bsdf.inputs["Alpha"])
        for o in objs.values():
            o.data.materials.clear()
            o.data.materials.append(mat)
    else:
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light = "STUDIO"
        sh.color_type = "OBJECT"
        sh.show_object_outline = True
        sh.object_outline_color = (0.1, 0.1, 0.12)
        sh.show_cavity = True
        sh.cavity_type = "WORLD"
        sh.show_specular_highlight = True
        scene.display.render_aa = "16"

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.type = "ORTHO"
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return scene, objs, cam


def set_color(obj, rgb):
    # See-through parts (e.g. polycarbonate guards) keep their opacity from parts.json.
    obj.color = (*rgb[:3], obj.get("opacity", 1.0))


def lighten(rgb, t=0.55):
    return tuple(c + (g - c) * t for c, g in zip(rgb, GHOST))


def set_res(scene, w, h):
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100


def world_corners(objs):
    bpy.context.view_layer.update()  # matrix_world is stale after moving objects
    pts = []
    for o in objs:
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    return pts


def view_basis(az, el):
    az, el = math.radians(az), math.radians(el)
    to_cam = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    rot = (-to_cam).to_track_quat("-Z", "Y").to_matrix()
    return to_cam, rot


def frame(scene, cam, pts, az, el, margin=1.12):
    """Point an orthographic camera at the points from (azimuth, elevation) and fit them."""
    to_cam, rot = view_basis(az, el)
    right, up = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    xs, ys, zs = [p.dot(right) for p in pts], [p.dot(up) for p in pts], [p.dot(to_cam) for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    depth = max(zs) - min(zs)
    aspect = scene.render.resolution_x / scene.render.resolution_y
    cam.data.ortho_scale = max(w, h * aspect, 1e-4) * margin if aspect >= 1 else max(w / aspect, h, 1e-4) * margin
    cam.location = right * cx + up * cy + to_cam * (max(zs) + depth + 1.0)
    cam.rotation_euler = rot.to_euler()
    cam.data.clip_start = 0.001
    cam.data.clip_end = depth * 4 + 10


def render_to(scene, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def show_only(objs, visible):
    for name, o in objs.items():
        o.hide_render = name not in visible


def place(obj, offset_mm=(0, 0, 0)):
    rest = Vector(obj["rest"])
    obj.location = rest + Vector(offset_mm) * MM


# ---------------------------------------------------------------- arrows

def make_arrow(name, start, end, radius):
    vec = end - start
    length = vec.length
    if length < 1e-6:
        return None
    head = min(length * 0.35, radius * 7)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius, radius2=radius, depth=length - head,
                          matrix=Matrix.Translation((0, 0, (length - head) / 2)))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=radius * 2.6, radius2=0, depth=head,
                          matrix=Matrix.Translation((0, 0, length - head / 2)))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = start
    obj.rotation_euler = vec.to_track_quat("Z", "Y").to_euler()
    set_color(obj, ACCENT)
    if bpy.context.scene.render.engine == "CYCLES":
        obj.data.materials.append(bpy.data.materials["ObjectColor"])
    return obj


def clear_arrows():
    for o in list(bpy.data.objects):
        if o.name.startswith("Arrow"):
            bpy.data.objects.remove(o)


# ---------------------------------------------------------------- images

def badge(path, number):
    im = Image.open(path).convert("RGB")
    d = ImageDraw.Draw(im)
    r = int(im.height * 0.06)
    d.ellipse((r * 0.5, r * 0.5, r * 2.5, r * 2.5), fill=(25, 25, 30))
    f = font(int(r * 1.15))
    d.text((r * 1.5, r * 1.5), str(number), fill="white", font=f, anchor="mm")
    im.save(path)


def contact_sheet(items, out, cols=4, tile=300):
    """items: list of (image_path, caption). Writes one grid image Claude can review at a glance."""
    if not items:
        return
    rows = math.ceil(len(items) / cols)
    cap_h = 44
    sheet = Image.new("RGB", (cols * tile, rows * (tile + cap_h)), "white")
    d = ImageDraw.Draw(sheet)
    f = font(15)
    for i, (path, caption) in enumerate(items):
        x, y = (i % cols) * tile, (i // cols) * (tile + cap_h)
        im = Image.open(path).convert("RGB")
        im.thumbnail((tile - 8, tile - 8))
        sheet.paste(im, (x + (tile - im.width) // 2, y + 4))
        for k, line in enumerate(caption.split("\n")[:2]):
            d.text((x + 6, y + tile + 2 + k * 19), line[:38], fill=(20, 20, 20), font=f)
        d.rectangle((x, y, x + tile - 1, y + tile + cap_h - 1), outline=(220, 220, 220))
    sheet.save(out)


# ---------------------------------------------------------------- passes

def render_parts(project, scene, objs, cam, parts, cam_cfg):
    out = project.parts_dir
    out.mkdir(parents=True, exist_ok=True)
    families = {}
    for p in parts.values():
        families.setdefault(p["family"], []).append(p["id"])
    index, items = [], []
    az, el = cam_cfg["azimuth"], cam_cfg["elevation"]
    for fam, ids in families.items():
        first = parts[ids[0]]
        key = ids[0]
        # Isolated view
        set_res(scene, 600, 600)
        show_only(objs, {key})
        for o in objs.values():
            place(o)
        set_color(objs[key], first["color"])
        frame(scene, cam, world_corners([objs[key]]), az, el, 1.2)
        iso = out / f"{key}.png"
        render_to(scene, iso)
        # In context: highlighted inside the whole assembly
        set_res(scene, 800, 600)
        show_only(objs, set(objs))
        for name, o in objs.items():
            set_color(o, ACCENT if name in ids else GHOST)
        frame(scene, cam, world_corners(objs.values()), az, el)
        ctx = out / f"{key}_ctx.png"
        render_to(scene, ctx)
        index.append({"family": fam, "image": iso.name, "context": ctx.name, "ids": ids, "name": first["proto"],
                      "kind": first["kind"], "count": len(ids)})
        items.append((iso, f"{key}{'  ×' + str(len(ids)) if len(ids) > 1 else ''}\n{first['kind']} · {first['proto']}"))
    for name, o in objs.items():
        set_color(o, parts[name]["color"])
    contact_sheet(items, out / "sheet.png")
    write_json(out / "index.json", index)
    print(f"Rendered {len(index)} part thumbnails -> parts/sheet.png")


def render_steps(project, scene, objs, cam, parts, resolved):
    out = project.steps_dir
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("step_*.png"):
        old.unlink()
    set_res(scene, 1600, 1100)
    diag = read_json(project.parts_json)["diagonal_mm"] * MM
    items = []
    for step in resolved["steps"]:
        cam_cfg = step.get("camera") or resolved["camera"]
        az, el = cam_cfg["azimuth"], cam_cfg["elevation"]
        clear_arrows()
        before = set(step["placed_before"]) | set(resolved["unplaced"])
        current = set(step["parts"])
        show_only(objs, before | current)
        for name in before:
            place(objs[name])
            set_color(objs[name], lighten(parts[name]["color"]))
        arrows = []
        for i, name in enumerate(step["parts"]):
            mv = step["moves"][name]
            place(objs[name], mv["offset_mm"])
            set_color(objs[name], parts[name]["color"])
            if i < 16:
                # A short arrow just ahead of the part, pointing the way it travels.
                d = Vector(mv["offset_mm"]).normalized()
                c = Vector(parts[name]["center"]) * MM
                lo = min(d.dot(Vector(k) * MM) for k in _corners(parts[name]))
                travel = Vector(mv["offset_mm"]).length * MM
                lead = c + d * (lo - d.dot(c)) + d * travel  # leading face, at the offset position
                length = min(travel * 0.55, diag * 0.16)
                start = lead - d * diag * 0.015
                a = make_arrow(f"Arrow{i}", start, start - d * length, diag * 0.005)
                if a:
                    arrows.append(a)
        visible = [objs[n] for n in before | current] + arrows
        pts = world_corners(visible)
        if step.get("zoom"):
            # Close-up: frame the new parts (where they arrive from and where they go) with some of
            # the machine around them for context, instead of the whole machine.
            new = world_corners([objs[n] for n in current] + arrows)
            for name in current:
                place(objs[name])
            new += world_corners([objs[n] for n in current])
            for name in current:
                place(objs[name], step["moves"][name]["offset_mm"])
            lo = Vector((min(p.x for p in new), min(p.y for p in new), min(p.z for p in new)))
            hi = Vector((max(p.x for p in new), max(p.y for p in new), max(p.z for p in new)))
            c, h = (lo + hi) / 2, (hi - lo) / 2 * (step["zoom"] if isinstance(step["zoom"], (int, float)) and step["zoom"] > 1 else 1.5)
            h = Vector((max(h.x, diag * 0.06), max(h.y, diag * 0.06), max(h.z, diag * 0.06)))
            pts = [c + Vector((sx * h.x, sy * h.y, sz * h.z)) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
        frame(scene, cam, pts, az, el)
        path = out / f"step_{step['index']:02d}.png"
        render_to(scene, path)
        badge(path, step["index"])
        items.append((path, f"{step['index']}. {step['title']}\n{', '.join(step['parts'])}"))
    clear_arrows()
    contact_sheet(items, out / "sheet.png", cols=3, tile=420)
    print(f"Rendered {len(items)} step images -> steps/sheet.png")


def _corners(p):
    lo, hi = p["bbox_min"], p["bbox_max"]
    return [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def render_overview(project, scene, objs, cam, parts, resolved):
    out = project.build / "overview"
    set_res(scene, 1600, 1100)
    az, el = resolved["camera"]["azimuth"], resolved["camera"]["elevation"]
    show_only(objs, set(objs))
    for name, o in objs.items():
        place(o)
        set_color(o, parts[name]["color"])
    frame(scene, cam, world_corners(objs.values()), az, el)
    render_to(scene, out / "assembled.png")
    moves = {n: m["offset_mm"] for s in resolved["steps"] for n, m in s["moves"].items()}
    for name, o in objs.items():
        place(o, [v * 0.6 for v in moves.get(name, (0, 0, 0))])
    frame(scene, cam, world_corners(objs.values()), az, el)
    render_to(scene, out / "exploded.png")
    for o in objs.values():
        place(o)
    print("Rendered overview/assembled.png and overview/exploded.png")
    usage = resolved.get("usage")
    if usage:  # the finished assembly, framed on the parts you use, for the "How to use it" slide
        set_res(scene, 1100, 1140)  # about the shape of the slide's picture card
        focus = [objs[f] for f in usage["focus"] if f in objs] or list(objs.values())
        frame(scene, cam, world_corners(focus), usage["camera"]["azimuth"], usage["camera"]["elevation"], margin=1.35)
        render_to(scene, out / "usage.png")
        print("Rendered overview/usage.png")


def animate(scene, objs, cam, parts, resolved, size, fps, move, hold, first_len, end_hold, margin=1.08, shift_y=0.0,
            step_lens=None):
    """Keyframe the assembly: each step's parts fly in along their path, highlighted, and the camera
    follows each step's view. `step_lens` (frames per step) overrides first_len/move+hold, e.g. to
    fit narration. Returns ([(start, stop) frames per step], last frame)."""
    n_steps = len(resolved["steps"])
    lens = step_lens or [first_len] + [move + hold] * (n_steps - 1)
    set_res(scene, *size)
    if scene.render.engine == "CYCLES" and os.environ.get("ASM_RENDER") != "cycles":
        # Animation stays fast and clean in Workbench.
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        sh.light, sh.color_type, sh.show_object_outline, sh.show_cavity = "STUDIO", "OBJECT", True, True
        scene.render.use_freestyle = False
    scene.render.fps = fps
    az, el = resolved["camera"]["azimuth"], resolved["camera"]["elevation"]

    for o in [*objs.values(), cam, cam.data]:
        o.animation_data_clear()
    # Corners of every part at rest; a part on its way in is the same box moved by its offset.
    for o in objs.values():
        place(o)
    bpy.context.view_layer.update()
    rest = {name: [o.matrix_world @ Vector(c) for c in o.bound_box] for name, o in objs.items()}
    f = 1
    unplaced = set(resolved["unplaced"])
    for name, o in objs.items():
        set_color(o, parts[name]["color"])
        o.hide_render = name not in unplaced
        o.keyframe_insert("hide_render", frame=1)
    first = True
    spans = []  # (start frame, end frame, camera) per step
    for i, s in enumerate(resolved["steps"]):
        spans.append((f, f + lens[i], s.get("camera") or resolved["camera"]))
        for name in s["parts"]:
            o = objs[name]
            o.hide_render = True
            o.keyframe_insert("hide_render", frame=max(1, f - 1))
            o.hide_render = False
            o.keyframe_insert("hide_render", frame=f)
            place(o, s["moves"][name]["offset_mm"])
            o.keyframe_insert("location", frame=f)
            place(o)
            o.keyframe_insert("location", frame=f + (1 if first else move))
            if not first:
                o.color = (*ACCENT, o.get("opacity", 1.0))
                o.keyframe_insert("color", frame=f)
                o.keyframe_insert("color", frame=f + move - 6)
                set_color(o, parts[name]["color"])
                o.keyframe_insert("color", frame=f + move + 2)
        f += lens[i]
        first = False
    end = f + end_hold
    animate_camera(scene, cam, resolved, rest, spans, end, move, margin)
    cam.data.shift_y = shift_y
    scene.frame_start, scene.frame_end = 1, end
    return [(a, b) for a, b, _ in spans], end


def animate_camera(scene, cam, resolved, rest, spans, end, move, margin):
    """The camera follows the build: each step is framed on what's placed so far plus the new parts
    (where they come from and where they go), in that step's view, with a gentle orbit over the
    whole video. Between steps it eases to the next framing (keyed every few frames, so it stays
    aimed at the model while it swings). The zoom only ever widens, so the model never pumps."""
    steps = resolved["steps"]
    sway = lambda fr: -20 + 40 * (fr - 1) / max(end - 1, 1)  # noqa: E731
    everything = [p for c in rest.values() for p in c]
    centre = sum(everything, Vector()) / len(everything)
    reach = max((p - centre).length for p in everything) * 3 + 1.0
    aspect = scene.render.resolution_x / scene.render.resolution_y

    def fit(pts, az, el):
        """(world point to aim at, ortho scale) that fits `pts` seen from az/el."""
        to_cam, rot = view_basis(az, el)
        right, up = rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
        xs, ys, zs = [p.dot(right) for p in pts], [p.dot(up) for p in pts], [p.dot(to_cam) for p in pts]
        aim = right * (min(xs) + max(xs)) / 2 + up * (min(ys) + max(ys)) / 2 + to_cam * (min(zs) + max(zs)) / 2
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        return aim, max(w, h * aspect, 1e-4) * margin if aspect >= 1 else max(w / aspect, h, 1e-4) * margin

    euler = [None]

    def key(fr, az, el, aim, scale):
        to_cam, rot = view_basis(az, el)
        cam.location = aim + to_cam * reach
        euler[0] = rot.to_euler("XYZ", euler[0]) if euler[0] else rot.to_euler("XYZ")
        cam.rotation_euler = euler[0]
        cam.data.ortho_scale = scale
        cam.keyframe_insert("location", frame=fr)
        cam.keyframe_insert("rotation_euler", frame=fr)
        cam.data.keyframe_insert("ortho_scale", frame=fr)

    placed = set(resolved["unplaced"])
    views, scale = [], 0.0
    for s, (start, stop, cfg) in zip(steps, spans):
        pts = [p for n in placed for p in rest[n]]
        for name in s["parts"]:
            off = Vector(s["moves"][name]["offset_mm"]) * MM
            pts += rest[name] + [p + off for p in rest[name]]
        placed |= set(s["parts"])
        views.append((pts, cfg))

    def state(i, fr, ahead=False):
        """Camera for step i at frame fr. `ahead` also takes in where the next step's parts appear
        (they pop in at the start of their step, before the camera has moved on)."""
        nonlocal scale
        pts, cfg = views[i]
        if ahead and i + 1 < len(views):
            pts = pts + views[i + 1][0]
        az, el = cfg["azimuth"] + sway(fr), cfg["elevation"]
        aim, need = fit(pts, az, el)
        scale = max(scale, need)
        return az, el, aim, scale

    cam.data.clip_start = 0.001
    cam.data.clip_end = reach * 2 + 10
    smooth = lambda t: t * t * (3 - 2 * t)  # noqa: E731
    for i, (start, stop, cfg) in enumerate(spans):
        if i == 0:
            key(1, *state(0, 1))
        else:
            # Ease from the previous step's framing to this one's while the parts fly in.
            a = state(i - 1, start, ahead=True)
            settle = min(start + max(move, 12), stop)
            b = state(i, settle)
            for fr in range(start, settle, 3):
                t = smooth((fr - start) / (settle - start))
                key(fr, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2].lerp(b[2], t),
                    a[3] + (b[3] - a[3]) * t)
            key(settle, *b)
        key(stop, *state(i, stop, ahead=True))
    key(end, *state(len(spans) - 1, end))
    for owner in (cam, cam.data):  # steady orbit within a step (the swings are keyed densely anyway)
        for c in fcurves(owner.animation_data.action):
            for k in c.keyframe_points:
                k.interpolation = "LINEAR"


def fcurves(action):
    if hasattr(action, "layers") and action.layers:  # Blender 4.4+ layered actions
        return [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags for c in bag.fcurves]
    return list(action.fcurves)


def no_cache(seq):
    """A straight encode never revisits a frame: the sequencer's frame cache only eats memory (GBs)."""
    for attr in ("use_cache_raw", "use_cache_preprocessed", "use_cache_composite", "use_cache_final"):
        if hasattr(seq, attr):
            setattr(seq, attr, False)
    try:
        bpy.context.preferences.system.memory_cache_limit = 256
    except (AttributeError, TypeError):
        pass


def video_slice(total, k, n):
    """First and last frame (1-based) of slice k of n."""
    return 1 + k * total // n, (k + 1) * total // n


def video_workers(frames):
    """How many processes render the video: ASM_VIDEO_WORKERS, else up to 4 on a multi-core machine
    for anything longer than a couple of minutes (each process needs about 1-2 GB of memory)."""
    if os.environ.get("ASM_VIDEO_WORKERS"):
        return max(1, int(os.environ["ASM_VIDEO_WORKERS"]))
    return 1 if frames < 24 * 120 else max(1, min(4, (os.cpu_count() or 2) // 2))


def render_slices(project, n):
    """Render the video's n slices in parallel child processes; returns their files in order."""
    import subprocess

    procs = []
    for k in range(n):
        log = open(project.build / f"videochunk{k}.log", "w")
        cmd = [sys.executable, str(Path(__file__).resolve()), project.dir.name, "--only", "video", "--quality", QUALITY]
        procs.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                                       env={**os.environ, "ASM_VIDEO_CHUNK": f"{k}/{n}"}), log))
    pieces = []
    for k, (p, log) in enumerate(procs):
        p.wait()
        log.close()
        path = project.build / f"videochunk{k}.mp4"
        if p.returncode or not path.exists():
            raise SystemExit(f"Video slice {k + 1} of {n} failed: see build/videochunk{k}.log")
        pieces.append(path)
    for k in range(n):
        (project.build / f"videochunk{k}.log").unlink(missing_ok=True)
    print(f"  rendered the video in {n} parallel slices")
    return pieces


def encode(scene, project, name, audio=False, lossless=False):
    """Render `scene` (3D or sequencer) to build/<name>.mp4 as H.264 (+ AAC if it has sound strips).
    `lossless` (visually) is for intermediate files that get encoded again."""
    im = scene.render.image_settings
    if "media_type" in im.bl_rna.properties.keys():
        im.media_type = "VIDEO"
    im.file_format = "FFMPEG"
    ff = scene.render.ffmpeg
    ff.format = "MPEG4"
    ff.codec = "H264"
    ff.constant_rate_factor = "PERC_LOSSLESS" if lossless else "HIGH"
    if audio:
        ff.audio_codec = "AAC"
        ff.audio_bitrate = 128
        ff.audio_channels = "MONO"
        ff.audio_mixrate = 44100
    else:
        ff.audio_codec = "NONE"
    out = project.build / f"{name}.mp4"
    if out.exists():
        out.unlink()
    scene.render.filepath = str(project.build / f"{name}_")
    bpy.ops.render.render(animation=True, scene=scene.name)
    produced = sorted(project.build.glob(f"{name}_*.mp4"))
    if produced:
        produced[-1].rename(out)
    return out


def render_animation(project, scene, objs, cam, parts, resolved, fps=24):
    """build/animation.mp4: short and silent, embedded in the instructions page and the presentation.
    build/animation_steps.json says where each step's clip starts and ends (seconds)."""
    spans, end = animate(scene, objs, cam, parts, resolved, (1280, 720), fps, move=30, hold=10, first_len=12,
                         end_hold=fps * 2)
    encode(scene, project, "animation")
    write_json(project.build / "animation_steps.json", {
        "fps": fps, "duration": end / fps,
        "steps": [{"index": s["index"], "start": (a - 1) / fps, "end": (b - 1) / fps}
                  for s, (a, b) in zip(resolved["steps"], spans)],
    })
    print(f"Rendered animation.mp4 ({end} frames, {end / fps:.1f}s)")


def caption_card(path, step, count, size=(1920, 1080), save=True):
    """Transparent overlay with a caption band along the bottom: number, title, text, note."""
    from slides import ACCENT, DARK

    W, H = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, x1, pad = 48, W - 48, 30
    tx = x0 + pad + 84 + 28                    # text column, right of the number circle
    tw = x1 - pad - tx - 120                   # leave room for "3 / 12"
    f_title, f_text, f_note = font(46), font(32, bold=False), font(30, bold=False)
    text = wrap(step["text"], f_text, tw)
    if len(text) > 2:                          # keep the band compact: two lines of text at most
        text = text[:2]
        while f_text.getlength(text[1] + "…") > tw:
            text[1] = text[1].rsplit(" ", 1)[0]
        text[1] += "…"
    note = wrap("Note: " + step["note"], f_note, tw)[:1] if step["note"] else []
    band = pad + 56 + len(text) * 42 + len(note) * 42 + pad
    y0 = H - 48 - band
    d.rounded_rectangle((x0, y0, x1, H - 48), radius=22, fill=(*bytes.fromhex(DARK), 236))
    cx, cy = x0 + pad + 42, y0 + pad + 30
    d.ellipse((cx - 42, cy - 42, cx + 42, cy + 42), fill=(*bytes.fromhex(ACCENT), 255))
    d.text((cx, cy), str(step["index"]), font=font(44), fill="white", anchor="mm")
    d.text((x1 - pad, y0 + pad + 30), f"{step['index']} / {count}", font=font(30, bold=False),
           fill=(174, 180, 190), anchor="rm")
    y = y0 + pad + 30
    d.text((tx, y), step["title"], font=f_title, fill="white", anchor="lm")
    y += 28 + 6
    for ln in text:
        d.text((tx, y + 21), ln, font=f_text, fill=(213, 217, 224), anchor="lm")
        y += 42
    for ln in note:
        d.text((tx, y + 21), ln, font=f_note, fill=(255, 179, 107), anchor="lm")
        y += 42
    if save:
        im.save(path)
    return band + 48


def narration_for_video(project, resolved, parts):
    """The recorded narration (from `asm narrate`) for the title, each step and the end, or None."""
    from narration import script, up_to_date

    path = project.build / "narration.json"
    if not path.exists():
        return None
    man = read_json(path)["items"]
    sc = script(resolved, len(parts), [])
    groups = {"title": sc["title"], "done": sc["done"], **{n: items for n, items in sc["steps"].items()}}
    if not up_to_date([i for items in groups.values() for i in items], man):
        print("  (narration is out of date with the steps: video made without voice; run `asm narrate`)")
        return None
    return {g: [(project.build / man[i["key"]]["file"], man[i["key"]]["dur"]) for i in items] for g, items in groups.items()}


def render_video(project, scene, objs, cam, parts, resolved, fps=24):
    """build/video.mp4: 1080p presentation video. Title card, every step with a caption (number,
    title, text, note), then an end card, composed in Blender's sequencer. With recorded narration
    (`asm narrate`) each part is read aloud and stays on screen as long as its narration needs."""
    import math

    import slides

    W, H = 1920, 1080
    cards = project.build / "video"
    cards.mkdir(exist_ok=True)
    steps = resolved["steps"]
    slice_only = bool(os.environ.get("ASM_VIDEO_CHUNK"))  # the parent process already wrote the cards
    band = max(caption_card(cards / f"caption_{s['index']:02d}.png", s, len(steps), save=not slice_only)
               for s in steps)
    if not slice_only:
        slides.to_png(slides.title_slide(project, resolved, parts), cards / "title.png")
        slides.to_png(slides.done_slide(project, resolved, parts), cards / "end.png")

    voice = narration_for_video(project, resolved, parts)
    gap, lead = 0.3, 0.6                      # seconds between lines; voice starts this far into a step
    talk = lambda g: sum(d for _, d in voice[g]) + gap * (len(voice[g]) - 1) if voice else 0  # noqa: E731
    move = 36
    step_lens = [max(fps * 3 + (0 if i == 0 else move), math.ceil((lead + talk(s["index"]) + 0.9) * fps))
                 for i, s in enumerate(steps)] if voice else None

    # The model lives in the space above the caption band: zoom out to fit it, shift the view down.
    free = (H - band) / H
    spans, end = animate(scene, objs, cam, parts, resolved, (W, H), fps, move=move, hold=fps * 3,
                         first_len=fps * 3, end_hold=fps, margin=1.0 / free, shift_y=-(1 - free) / 2 * H / W,
                         step_lens=step_lens)

    xfade = 10
    title_len = max(fps * 3, math.ceil((talk("title") + 1.4) * fps))
    end_len = max(fps * 4, math.ceil((talk("done") + 2.0) * fps))
    edit = bpy.data.scenes.new("Video")
    set_res(edit, W, H)
    edit.render.fps = fps
    edit.view_settings.view_transform = "Standard"  # the default (AgX) greys the white background
    seq = edit.sequence_editor_create()
    strips = seq.strips if hasattr(seq, "strips") else seq.sequences
    start = title_len - xfade + 1             # 3D animation starts under the fading title card
    strips.new_scene("Assembly", scene, 1, start)

    def card(name, path, channel, first, length):
        s = strips.new_image(name, str(path), channel, first, fit_method="ORIGINAL")
        s.frame_final_duration = length
        s.blend_type = "ALPHA_OVER"
        return s

    def fade(s, frames):
        for fr, alpha in frames:
            s.blend_alpha = alpha
            s.keyframe_insert("blend_alpha", frame=fr)

    t = card("Title", cards / "title.png", 3, 1, title_len)
    fade(t, [(title_len - xfade, 1.0), (title_len, 0.0)])
    for s, (a, b) in zip(steps, spans):
        last = s is steps[-1]
        c = card(f"Caption {s['index']}", cards / f"caption_{s['index']:02d}.png", 2, start + a - 1,
                 (end - a + 1) if last else (b - a))
        fade(c, [(start + a - 1, 0.0), (start + a + 5, 1.0)])
    end_start = start + end - 12
    e = card("End", cards / "end.png", 3, end_start, end_len)
    fade(e, [(end_start, 0.0), (end_start + 12, 1.0)])
    edit.frame_start, edit.frame_end = 1, end_start + end_len - 1

    no_cache(seq)

    # Long videos render in slices in parallel processes (Blender draws one frame at a time on one
    # core), then the slices are joined and the narration laid over them.
    chunk = os.environ.get("ASM_VIDEO_CHUNK")       # "k/n": this process renders slice k of n
    if chunk:
        k, n = map(int, chunk.split("/"))
        edit.frame_start, edit.frame_end = video_slice(edit.frame_end, k, n)
        encode(edit, project, f"videochunk{k}", lossless=True)
        return None
    workers = video_workers(edit.frame_end)
    if workers > 1:
        pieces = render_slices(project, workers)
        join = bpy.data.scenes.new("Joined")
        set_res(join, W, H)
        join.render.fps = fps
        join.view_settings.view_transform = "Standard"
        jseq = join.sequence_editor_create()
        no_cache(jseq)
        strips = jseq.strips if hasattr(jseq, "strips") else jseq.sequences
        for k, path in enumerate(pieces):
            strips.new_movie(f"Slice {k}", str(path), 1, video_slice(edit.frame_end, k, workers)[0],
                             fit_method="ORIGINAL")
        join.frame_start, join.frame_end = 1, edit.frame_end
        edit = join

    if voice:
        def speak(group, first_frame):
            fr = first_frame
            for i, (path, dur) in enumerate(voice[group]):
                strips.new_sound(f"Voice {group} {i}", str(path), 4, round(fr))
                fr += (dur + gap) * fps

        speak("title", 8)
        for s, (a, _) in zip(steps, spans):
            speak(s["index"], start + a - 1 + lead * fps)
        speak("done", end_start + 14)

    out = encode(edit, project, "video", audio=bool(voice))
    if workers > 1:
        bpy.data.scenes.remove(edit)  # let go of the slice files
        for path in project.build.glob("videochunk*.mp4"):
            try:
                path.unlink()
            except OSError:  # still held open on Windows: harmless, the next render replaces it
                pass
    total = edit.frame_end / fps
    print(f"Rendered video.mp4 ({edit.frame_end} frames, {total // 60:.0f}:{total % 60:04.1f}, 1920x1080"
          f"{', narrated' if voice else ''})")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--only", choices=["parts", "steps", "anim", "overview", "video"])
    ap.add_argument("--quality", choices=["draft", "high"], default="draft")
    a = ap.parse_args()
    global QUALITY
    QUALITY = a.quality
    project = Project(a.name).require()
    parts = {p["id"]: p for p in read_json(project.parts_json)["parts"]}
    resolved = read_json(project.resolved_json)
    scene, objs, cam = setup_scene(project, a.quality)
    for name, o in objs.items():
        o["opacity"] = parts[name].get("opacity", 1.0)
        set_color(o, parts[name]["color"])
    # The narrated video is slow (~30 min for a big model) and only made when asked for: --only video.
    jobs = [a.only] if a.only else ["parts", "steps", "overview", "anim"]
    if "video" in jobs and not (project.build / "overview" / "assembled.png").exists():
        jobs.insert(0, "overview")  # the title and end cards use it
    if "parts" in jobs:
        render_parts(project, scene, objs, cam, parts, resolved["camera"])
    if "steps" in jobs:
        render_steps(project, scene, objs, cam, parts, resolved)
    if "overview" in jobs:
        render_overview(project, scene, objs, cam, parts, resolved)
    if "anim" in jobs:
        render_animation(project, scene, objs, cam, parts, resolved)
    if "video" in jobs:
        render_video(project, scene, objs, cam, parts, resolved)


if __name__ == "__main__":
    main()
