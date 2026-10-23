"""steps.yaml: the assembly order.

draft_steps() writes a first guess from the contact graph plus a collision check (each
part must be able to slide in along a straight path). It is a starting point, meant to be
reviewed and rewritten by Claude or a person. resolve() turns steps.yaml into concrete
motion (direction and offset per part) for the renderer and the viewer.

steps.yaml format:
    title: Pillow Block Shaft Assembly
    camera: {azimuth: 35, elevation: 25}     # degrees, optional
    credit: "Design by …, CC BY 4.0"         # optional, shown on slides and in the video
    steps:
      - title: Fit the pillow blocks
        parts: [pillow_block_1, pillow_block_2]
        text: Place both pillow blocks on the base plate, bores lined up.
        direction: auto        # auto | +x -x +y -y +z -z | [x, y, z]  (applies to all parts in the step)
        directions: {}         # optional per-part override, e.g. {shaft_collar_1: -x}
        distance: 1.0          # multiplier on the automatic travel distance
        camera: {elevation: -30}  # optional per-step view, e.g. from below for underside work
        zoom: true             # optional close-up on the new parts (a number > 1 sets how much context)
        tools: []
        note: ""
    usage:                     # optional "How to use it" slide after the last step
      title: How to use it
      focus: [part_id, ...]    # parts the picture frames (the finished assembly is shown)
      camera: {azimuth: 200, elevation: 20}
      steps: [Short instruction, ...]
      note: ""                 # safety warning, shown in a box
"""
import re

import numpy as np
import yaml

from analyze import AXES, Geometry, axis_name
from common import read_json, write_json


def _plural(name, n):
    return f"{n}× {name}" if n > 1 else name


def _family_name(part):
    return part["proto"] or part["name"].split(":")[0]


def draft_steps(project, force=False):
    if project.steps_yaml.exists() and not force:
        print(f"Keeping existing {project.steps_yaml.name} (use --force to redraft)")
        return
    geo = Geometry(project)
    parts = geo.parts
    contacts = {pid: set(p["contacts"]) for pid, p in parts.items()}
    fasteners = {pid for pid, p in parts.items() if p["kind"] == "fastener"}
    main = [pid for pid in parts if pid not in fasteners]
    family = lambda pid: parts[pid]["family"]  # noqa: E731

    placed, steps, warnings = [], [], []
    base = max(main or list(parts), key=lambda pid: (parts[pid]["volume_mm3"], len(contacts[pid])))
    steps.append({"parts": [base], "title": f"Start with the {_family_name(parts[base])}"})
    placed.append(base)

    def add_fasteners_for(group):
        """Fasteners whose contacts are now all in place get their own step after the group."""
        ready = sorted(
            f for f in fasteners - set(placed) if contacts[f] and contacts[f] <= set(placed) and contacts[f] & set(group)
        )
        by_family = {}
        for f in ready:
            by_family.setdefault(family(f), []).append(f)
        for fam_parts in by_family.values():
            name = _family_name(parts[fam_parts[0]])
            steps.append({"parts": fam_parts, "title": f"Fasten with {_plural(name, len(fam_parts))}"})
            placed.extend(fam_parts)

    add_fasteners_for([base])
    remaining = [pid for pid in main if pid not in placed]
    while remaining:
        touching = [pid for pid in remaining if contacts[pid] & set(placed)] or remaining
        clear = {pid: geo.best_axis(pid, placed) for pid in touching}
        valid = [pid for pid in touching if clear[pid]] or touching

        # Avoid placing a part that would trap another part that can currently go in.
        check = sorted(valid, key=lambda pid: -parts[pid]["volume_mm3"])[:25]

        def blocks(c):
            return any(
                geo.best_axis(o, placed + [c]) is None
                for o in check
                if o != c and family(o) != family(c) and clear.get(o)
            )

        pick = max(valid, key=lambda pid: (not blocks(pid), parts[pid]["volume_mm3"]))
        if not clear.get(pick):
            warnings.append(f"{pick}: no straight, collision-free path found; check this step")
        group = sorted(pid for pid in valid if family(pid) == family(pick))
        name = _family_name(parts[pick])
        on = sorted({_family_name(parts[c]) for g in group for c in contacts[g] & set(placed)})
        title = f"Fit the {_plural(name, len(group))}" + (f" to the {on[0]}" if len(on) == 1 else "")
        steps.append({"parts": group, "title": title})
        placed.extend(group)
        add_fasteners_for(group)
        remaining = [pid for pid in main if pid not in placed]

    leftovers = sorted(fasteners - set(placed))
    if leftovers:
        steps.append({"parts": leftovers, "title": "Fit the remaining fasteners"})

    first = geo.data["parts"][0]
    out = {
        "title": first["path"][0] if first["path"] else project.name,
        "camera": {"azimuth": 35, "elevation": 25},
        "steps": [
            {"title": s["title"], "parts": s["parts"], "text": "", "direction": "auto", "distance": 1.0, "tools": [], "note": ""}
            for s in steps
        ],
    }
    header = (
        "# Assembly order. Drafted automatically. Review it: reorder steps, regroup parts,\n"
        "# set directions (+x -x +y -y +z -z or [x,y,z]) and write the text.\n"
        "# Part ids are listed in build/parts.json and pictured in build/parts/sheet.png.\n"
    )
    project.steps_yaml.write_text(header + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
    print(f"Drafted {len(steps)} steps -> {project.steps_yaml.name}")
    for w in warnings:
        print(f"  warning: {w}")


ROTATE_IN = re.compile(r"t-?slot nut|\bt-nut|drop-in|hammer nut", re.I)
FLEXIBLE = re.compile(r"\b(belt|cable|hose|tube|tubing|wire|wiring|harness|chain|strap|spring)s?\b", re.I)
RIGID = re.compile(r"\b(gland|duct|tray|grommet|bracket|clamp|tie|mount|mounting|cover|pulley|tensioner|guide)\b", re.I)


def _drop_in_axis(parts, pid, placed):
    """For a nut inside a profile slot: out of the slot face, i.e. along the nut's thinnest dimension,
    away from the centre of the profile it sits in."""
    p = parts[pid]
    c = np.array(p["center"], float)
    ax = int(np.argmin(p["size"]))
    host = [q for q in placed if np.all(np.array(parts[q]["bbox_min"]) <= c) and np.all(c <= np.array(parts[q]["bbox_max"]))]
    sign = 1.0
    if host:
        h = min(host, key=lambda q: np.prod(parts[q]["size"]))
        sign = 1.0 if c[ax] >= parts[h]["center"][ax] else -1.0
    v = np.zeros(3)
    v[ax] = sign
    return v


def _parse_direction(d):
    if isinstance(d, str) and d in AXES:
        return AXES[d]
    if isinstance(d, (list, tuple)) and len(d) == 3 and np.linalg.norm(d) > 0:
        return np.array(d, float) / np.linalg.norm(d)
    return None


def _travel(parts, pid, d, placed):
    """How far the part must back off along d to clear the placed parts it sits among (bounding
    boxes). Parts wholly further along its path (e.g. the leg at the far end of a rail) don't count."""
    lo, hi = np.array(parts[pid]["bbox_min"]), np.array(parts[pid]["bbox_max"])
    p_near = min(np.dot(c, d) for c in _corners(lo, hi))
    p_far = max(np.dot(c, d) for c in _corners(lo, hi))
    need = 0.0
    # Sideways overlap test on the axes across the path; also for directions a few degrees off an axis
    # (parts in a tilted sub-assembly), which would otherwise have to clear the whole machine.
    perp = [i for i in range(3) if abs(d[i]) < 0.5] if np.max(np.abs(d)) > 0.98 else None
    for q in placed:
        qlo, qhi = np.array(parts[q]["bbox_min"]), np.array(parts[q]["bbox_max"])
        if perp is not None and any(qhi[i] <= lo[i] + 1e-6 or qlo[i] >= hi[i] - 1e-6 for i in perp):
            continue  # not in the part's path
        if min(np.dot(c, d) for c in _corners(qlo, qhi)) >= p_far - 1e-6:
            continue  # wholly ahead: the part stops short of it
        q_far = max(np.dot(c, d) for c in _corners(qlo, qhi))
        need = max(need, q_far - p_near)
    return need


def _corners(lo, hi):
    return [np.array([x, y, z]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]


def resolve(project):
    """steps.yaml + parts.json -> build/steps_resolved.json (direction and offset per part, in mm)."""
    geo = Geometry(project)
    parts = geo.parts
    spec = yaml.safe_load(project.steps_yaml.read_text(encoding="utf-8"))
    placed, resolved, problems = [], [], []
    for n, step in enumerate(spec.get("steps") or [], 1):
        ids = [i for i in step.get("parts", []) if i in parts]
        problems += [f"step {n}: unknown part '{i}'" for i in step.get("parts", []) if i not in parts]
        problems += [f"step {n}: '{i}' was already placed in an earlier step" for i in ids if i in placed]
        ids = [i for i in ids if i not in placed]
        if not ids:
            continue
        step_dir = _parse_direction(step.get("direction", "auto"))
        overrides = step.get("directions") or {}
        moves = {}
        for pid in ids:
            d = _parse_direction(overrides.get(pid)) if pid in overrides else step_dir
            if ROTATE_IN.search(parts[pid]["name"]):
                # Drop-in T-slot nuts are tilted into the slot and twisted: no straight path exists, so
                # show them dropping in from the slot face and don't warn.
                moves[pid] = d if d is not None else _drop_in_axis(parts, pid, placed)
                continue
            if FLEXIBLE.search(parts[pid]["name"]) and not RIGID.search(parts[pid]["name"]):
                # Belts, cables, hoses and chains are threaded or routed, never slid in straight.
                moves[pid] = d if d is not None else AXES["+z"]
                continue
            if d is None:
                k = geo.best_axis(pid, placed)
                if k is None:
                    k = geo.preferred_axes(pid, placed)[0]
                    problems.append(f"step {n}: {pid} has no collision-free straight path (using {k})")
                d = geo.candidates(pid)[k]
            elif not geo.path_clear(pid, d, placed):
                hit = ", ".join(f"{q} ({f:.0%} of its surface)" for q, f in list(geo.blockers(pid, d, placed).items())[:3])
                problems.append(f"step {n}: {pid} would collide moving along {axis_name(d)} with {hit}")
            moves[pid] = d
        # Extra separation past the point where the part is clear: scaled to the step's biggest part
        # (a bearing doesn't need to hover a tenth of the machine's size away), within 3-10% of the model.
        biggest = max(max(parts[pid]["size"]) for pid in ids)
        gap = min(0.1 * geo.diag, max(0.03 * geo.diag, 2.0 * biggest))
        def travel(pid):
            t = _travel(parts, pid, moves[pid], placed)
            # A screw or nut only has to be seen backing out of its hole; its bounding box overlapping a
            # long neighbour (a beam beside the bolt) must not throw the whole step across the room.
            return min(t, 3.0 * max(parts[pid]["size"])) if parts[pid]["kind"] == "fastener" else t

        dist = (max(travel(pid) for pid in ids) + gap) if placed else 0.0
        dist *= float(step.get("distance", 1.0) or 1.0)
        resolved.append(
            {
                "index": len(resolved) + 1,
                "title": step.get("title", f"Step {n}"),
                "text": step.get("text", "") or "",
                "tools": step.get("tools", []) or [],
                "note": step.get("note", "") or "",
                "parts": ids,
                "moves": {
                    pid: {"direction": axis_name(moves[pid]), "offset_mm": [round(float(v), 3) for v in moves[pid] * dist]}
                    for pid in ids
                },
                "placed_before": list(placed),
                "camera": {**(spec.get("camera") or {"azimuth": 35, "elevation": 25}), **(step.get("camera") or {})},
                "zoom": step.get("zoom", False),
            }
        )
        placed += ids
    usage = spec.get("usage") or None
    if usage:
        problems += [f"usage: unknown part '{i}'" for i in usage.get("focus") or [] if i not in parts]
        usage = {
            "title": usage.get("title") or "How to use it",
            "focus": [i for i in usage.get("focus") or [] if i in parts],
            "camera": {**(spec.get("camera") or {"azimuth": 35, "elevation": 25}), **(usage.get("camera") or {})},
            "steps": [str(t) for t in usage.get("steps") or []],
            "note": usage.get("note", "") or "",
        }
    missing = [pid for pid in parts if pid not in placed]
    if missing:
        problems.append(f"parts not in any step (shown from the start): {', '.join(missing)}")
    out = {
        "title": spec.get("title", project.name),
        "credit": spec.get("credit", "") or "",
        "camera": spec.get("camera") or {"azimuth": 35, "elevation": 25},
        "unplaced": missing,
        "steps": resolved,
        "usage": usage,
        "problems": problems,
    }
    write_json(project.resolved_json, out)
    for p in problems:
        print(f"  warning: {p}")
    return out
