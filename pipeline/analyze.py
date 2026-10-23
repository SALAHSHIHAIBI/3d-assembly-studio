"""Geometry queries used to plan the assembly order: can a part slide in along a direction
without hitting parts that are already in place?"""
import numpy as np
import trimesh

from common import read_json

AXES = {
    "+x": np.array([1.0, 0, 0]), "-x": np.array([-1.0, 0, 0]),
    "+y": np.array([0, 1.0, 0]), "-y": np.array([0, -1.0, 0]),
    "+z": np.array([0, 0, 1.0]), "-z": np.array([0, 0, -1.0]),
}


def axis_name(v):
    for k, a in AXES.items():
        if np.allclose(a, v):
            return k
    return [round(float(x), 4) for x in v]


class Geometry:
    """Part meshes in the CAD frame (mm, Z-up) plus a ray-cast 'clear path' test."""

    def __init__(self, project, max_samples=400):
        self.data = read_json(project.parts_json)
        self.parts = {p["id"]: p for p in self.data["parts"]}
        self.diag = self.data["diagonal_mm"]
        scene = trimesh.load(project.model_glb, force="scene", process=False)
        self.meshes = {}
        for node in scene.graph.nodes_geometry:
            transform, geom = scene.graph[node]
            m = scene.geometry[geom].copy()
            m.apply_transform(transform)
            v = m.vertices * 1000.0  # glTF (Y-up, m) -> CAD (Z-up, mm)
            m.vertices = np.column_stack([v[:, 0], -v[:, 2], v[:, 1]])
            self.meshes[node] = m
        self.samples, self._own = {}, {}
        eps = max(self.diag * 0.002, 0.02)
        for pid, m in self.meshes.items():
            if len(m.faces) == 0:
                self.samples[pid] = np.zeros((0, 3))
                continue
            # Points spread over the surface (by area) plus every face centre for small features,
            # pulled slightly inside the part so touching faces don't count as collisions.
            pts, fidx = trimesh.sample.sample_surface(m, max_samples, seed=0)
            centers = m.triangles_center
            if len(centers) > max_samples:
                keep = np.random.default_rng(0).choice(len(centers), max_samples, replace=False)
            else:
                keep = np.arange(len(centers))
            normals = np.vstack([m.face_normals[fidx], m.face_normals[keep]])
            base = np.vstack([pts, centers[keep]])
            # Pull each point inside by eps, but never more than ~half the local wall thickness:
            # on sheet-metal or thin-walled parts a fixed eps would push points out the far side.
            depth = np.full(len(base), eps)
            start = base - normals * 0.01
            locs, idx, _ = m.ray.intersects_location(start, -normals, multiple_hits=False)
            if len(idx):
                depth[idx] = np.minimum(eps, 0.45 * np.linalg.norm(locs - start[idx], axis=1))
            self.samples[pid] = base - normals * depth[:, None]
        self.eps = eps
        self.lo = {pid: np.array(p["bbox_min"], float) for pid, p in self.parts.items()}
        self.hi = {pid: np.array(p["bbox_max"], float) for pid, p in self.parts.items()}

    def reach(self, pid):
        """How far a part must be able to slide out to count as free: about three times its own size,
        between 5% and 25% of the model's. Not infinity: a bracket sliding along a rail doesn't need
        to clear the leg at the far end, and a screw inside an enclosure only needs room near its hole."""
        return min(0.25 * self.diag, max(0.05 * self.diag, 3.0 * max(self.parts[pid]["size"])))

    def _first_hits(self, q, pts, direction, reach):
        """Indices of the points whose ray along direction enters part q within reach. Rays that start
        inside q (a screw's shank in a tapped hole, other modelled interference) exit through a face
        pointing the same way as the ray and don't count."""
        locs, idx, tri = self.meshes[q].ray.intersects_location(pts, np.tile(direction, (len(pts), 1)), multiple_hits=False)
        if not len(idx):
            return idx
        entering = self.meshes[q].face_normals[tri] @ direction < 0
        close = np.linalg.norm(locs - pts[idx], axis=1) < reach
        return idx[entering & close]

    def _in_path(self, pid, direction, ids, reach=None):
        """Parts among ids whose bounding box overlaps the box swept by pid along direction (up to
        `reach`). Only these can be hit, so each check touches a handful of meshes, not the whole
        machine (each part's ray structure is built once by trimesh and reused)."""
        reach = np.inf if reach is None else reach
        lo, hi = self.lo[pid] - self.eps, self.hi[pid] + self.eps
        lo, hi = lo.copy(), hi.copy()
        for i in range(3):
            if direction[i] > 1e-9:
                hi[i] += reach * direction[i]
            elif direction[i] < -1e-9:
                lo[i] += reach * direction[i]
        return [q for q in ids if q != pid and len(self.meshes[q].faces)
                and np.all(self.hi[q] >= lo) and np.all(self.lo[q] <= hi)]

    def path_clear(self, pid, direction, placed):
        """True if part pid can slide out along direction (for `reach`) without hitting placed parts."""
        pts = self.samples[pid]
        if len(pts) == 0:
            return True
        # Ignore a few stray rays grazing coincident faces. Fasteners get more slack: threads in tapped
        # holes and slots are often modelled as small overlaps.
        share = 0.03 if self.parts[pid]["kind"] == "fastener" else 0.005
        allowed = max(2, int(share * len(pts)))
        reach = self.reach(pid)
        hit = np.zeros(len(pts), bool)
        for q in self._in_path(pid, direction, placed, reach):
            todo = np.flatnonzero(~hit)
            hit[todo[self._first_hits(q, pts[todo], direction, reach)]] = True
            if hit.sum() > allowed:
                return False
        return True

    def blockers(self, pid, direction, placed):
        """Which placed parts are in the way, and what fraction of the part's surface hits each."""
        pts = self.samples[pid]
        out = {}
        if len(pts) == 0:
            return out
        reach = self.reach(pid)
        for q in self._in_path(pid, direction, placed, reach):
            hits = len(self._first_hits(q, pts, direction, reach))
            if hits:
                out[q] = round(hits / len(pts), 3)
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    def rest_score(self, pid, direction, placed):
        """Fraction of the part's surface that sits right against placed parts when looking back
        along -direction. A part set down onto a plate rests on it, so it arrives from above."""
        pts = self.samples[pid]
        if len(pts) == 0:
            return 0.0
        near = np.zeros(len(pts), bool)
        back = np.tile(-direction, (len(pts), 1))
        for q in self._in_path(pid, -direction, placed):
            locs, idx, _ = self.meshes[q].ray.intersects_location(pts, back, multiple_hits=False)
            if len(idx):
                near[idx[np.linalg.norm(locs - pts[idx], axis=1) < self.eps * 4]] = True
        return float(np.count_nonzero(near)) / len(pts)

    def own_axes(self, pid):
        """The part's principal axes {"long": v, "thin": v} when they are well defined and not along X, Y
        or Z: a bolt in a tilted head or a nut on a sloping face slides along its own axis."""
        if pid not in self._own:
            m, out = self.meshes.get(pid), {}
            if m is not None and len(m.vertices) >= 3:
                pts = np.unique(np.asarray(m.vertices).round(4), axis=0)
                _, _, vt = np.linalg.svd(pts - pts.mean(axis=0), full_matrices=False)
                ext = np.ptp(pts @ vt.T, axis=0)        # the part's size along each principal axis
                order = np.argsort(ext)
                lo, mid, hi = ext[order]
                if hi > 1.15 * mid:                     # a clear long axis (not a disc or a cube)
                    out["long"] = vt[order[2]]
                if lo < 0.85 * mid:                     # a clear thin axis (a nut or washer, not a rod)
                    out["thin"] = vt[order[0]]
                out = {k: v / np.linalg.norm(v) for k, v in out.items() if np.max(np.abs(v)) < 0.9995 * np.linalg.norm(v)}
            self._own[pid] = out
        return self._own[pid]

    def candidates(self, pid):
        """Directions a part may arrive along: the six world axes plus its own tilted axes, either way."""
        cand = dict(AXES)
        for v in self.own_axes(pid).values():
            for sv in (v, -v):
                cand[str(axis_name(sv))] = sv
        return cand

    def clear_axes(self, pid, placed):
        return [k for k, a in self.candidates(pid).items() if self.path_clear(pid, a, placed)]

    def preferred_axes(self, pid, placed):
        """Axes ordered from most to least natural for this part to arrive along."""
        p = self.parts[pid]
        center = np.array(p["center"], float)
        prefs = []  # (vector, either_sign)
        axis = np.array(p["long_axis"], float)
        own = self.own_axes(pid)
        if "long" in own:
            axis = own["long"]
        if p["kind"] == "fastener":
            size = np.array(p["size"], float)
            if size.min() < 0.6 * np.sort(size)[1]:   # flat (nut, washer): it travels along its thin axis
                axis = own["thin"] if "thin" in own else np.eye(3)[int(np.argmin(size))]
            shift = np.dot(np.array(p.get("centroid", p["center"]), float) - center, axis)
            length = abs(np.dot(np.array(p["size"], float), np.abs(axis))) or 1
            if abs(shift) > 0.02 * length:  # head end is heavier: insert head-first from that side
                prefs.append((axis if shift > 0 else -axis, False))
            prefs.append((axis, True))     # a nut or symmetric pin: along its axis, either way
        if placed:
            lo = np.min([self.parts[i]["bbox_min"] for i in placed], axis=0)
            hi = np.max([self.parts[i]["bbox_max"] for i in placed], axis=0)
            v = center - (lo + hi) / 2
            if np.linalg.norm(v) > 0.05 * self.diag:
                prefs.append((v / np.linalg.norm(v), False))
        prefs.append((axis, True))     # its own axis, either way (a fastener's screw axis)
        prefs.append((np.array([0, 0, 1.0]), False))

        def score(a):
            return max((abs(np.dot(a, q)) if sym else np.dot(a, q)) * (0.8 ** k) for k, (q, sym) in enumerate(prefs))

        cand = self.candidates(pid)
        return sorted(cand, key=lambda k: -score(cand[k]))

    def best_axis(self, pid, placed):
        clear = self.clear_axes(pid, placed)
        if not clear:
            return None
        prefs = self.preferred_axes(pid, placed)
        if self.parts[pid]["kind"] != "fastener":
            cand = self.candidates(pid)
            rest = {k: self.rest_score(pid, cand[k], placed) for k in clear}
            best = max(rest, key=rest.get)
            if rest[best] > 0.02:
                return best
        return next(k for k in prefs if k in clear)
