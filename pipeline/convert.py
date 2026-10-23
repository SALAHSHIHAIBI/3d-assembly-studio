"""STEP -> model.glb + parts.json.

Reads the assembly tree (names, colours, placements), meshes every part instance,
measures it, and finds which parts touch which. parts.json is what Claude reads to
reason about the assembly order.
"""
import re
from itertools import combinations

import numpy as np
import trimesh
from OCP.Bnd import Bnd_Box
from OCP.BRep import BRep_Tool
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepExtrema import BRepExtrema_ShapeProximity
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.GProp import GProp_GProps
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_ColorRGBA
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label

try:  # OCP 7.x
    from OCP.TDF import TDF_LabelSequence
except ImportError:  # OCP 8.x moved sequences into a collections module
    from OCP.OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS

_to_face = getattr(TopoDS, "Face_s", None) or TopoDS.Face  # OCP 7.x vs 8.x
from OCP.XCAFDoc import XCAFDoc_ColorCurv, XCAFDoc_ColorTool, XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_DocumentTool

from common import slug, write_json

FASTENER_RE = re.compile(
    r"\b(m\d+(\.\d+)?(x\d+)?|bolt|screw|nut|washer|rivet|dowel|pin|stud|spacer|standoff|circlip|"
    r"shcs|bhcs|fhcs|iso\s?\d+|din\s?\d+|hex)\b",
    re.I,
)
# Names some exporters stamp on every part instead of a real name.
PLACEHOLDER_RE = re.compile(r"open ?cascade|step translator|^(solid|body|part|shape|component|unnamed|noname)[\s_\-]*\d*$", re.I)
PALETTE = [(0.55, 0.57, 0.6), (0.25, 0.4, 0.65), (0.7, 0.45, 0.2), (0.35, 0.55, 0.35), (0.6, 0.3, 0.3)]


def _name(label):
    attr = TDataStd_Name()
    if label.FindAttribute(TDataStd_Name.GetID_s(), attr):
        return attr.Get().ToExtString().strip()
    return ""


def _rgba(c):
    rgb = c.GetRGB()
    return (rgb.Red(), rgb.Green(), rgb.Blue(), c.Alpha())


def _color(label):
    """(r, g, b, alpha) set on an assembly label, or None. Alpha < 1 = see-through (STEP transparency)."""
    c = Quantity_ColorRGBA()
    for kind in (XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_ColorCurv):
        if XCAFDoc_ColorTool.GetColor_s(label, kind, c):
            return _rgba(c)
    return None


def _shape_color(ct, shape):
    c = Quantity_ColorRGBA()
    for kind in (XCAFDoc_ColorGen, XCAFDoc_ColorSurf):
        if ct.GetColor(shape, kind, c):
            return _rgba(c)
    # Fall back to the first coloured face (common in SolidWorks/Creo exports).
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        if ct.GetColor(exp.Current(), XCAFDoc_ColorSurf, c):
            return _rgba(c)
        exp.Next()
    return None


def read_step(path):
    """Return a list of leaf part instances: dicts with name, path, shape (located), color, proto."""
    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone:
        raise SystemExit(f"Could not read STEP file: {path}")
    reader.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    leaves = []

    def walk(label, loc, path, color):
        name = _name(label)
        target = label
        if st.IsReference_s(label):
            target = TDF_Label()
            st.GetReferredShape_s(label, target)
            loc = loc.Multiplied(st.GetLocation_s(label))
            name = name or _name(target)
        color = _color(label) or _color(target) or color
        if st.IsAssembly_s(target):
            comps = TDF_LabelSequence()
            st.GetComponents_s(target, comps)
            for i in range(1, comps.Length() + 1):
                walk(comps.Value(i), loc, path + [name or "assembly"], color)
            return
        shape = st.GetShape_s(target)
        color = color or _shape_color(ct, shape)
        leaves.append(
            {
                "name": name or _name(target) or "Part",
                "proto": _name(target) or name or "Part",
                "path": path,
                "shape": shape.Moved(loc),
                "color": color,
            }
        )

    roots = TDF_LabelSequence()
    st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), TopLoc_Location(), [], None)

    # A STEP with no assembly structure (one compound of many solids): split into solids.
    if len(leaves) == 1:
        solids = []
        exp = TopExp_Explorer(leaves[0]["shape"], TopAbs_SOLID)
        while exp.More():
            solids.append(exp.Current())
            exp.Next()
        if len(solids) > 1:
            base = leaves[0]
            stem = base["name"] if re.search(r"[A-Za-z]", base["name"]) else "Part"
            leaves = [
                {**base, "name": f"{stem} {i:02d}", "proto": f"{stem} {i:02d}", "shape": s, "color": None}
                for i, s in enumerate(solids, 1)
            ]
    # Exports without real part names (e.g. "1", "2", "") get readable placeholders.
    def unnamed(n):
        return not re.search(r"[A-Za-z]", n) or bool(PLACEHOLDER_RE.search(n.strip()))

    for i, leaf in enumerate(leaves, 1):
        if unnamed(leaf["name"]):
            leaf["name"] = f"Part {i:02d}"
        if unnamed(leaf["proto"]):
            leaf["proto"] = leaf["name"]
        leaf["path"] = [p for p in leaf["path"] if not unnamed(p)]
    return leaves


def _face_count(shape):
    n, exp = 0, TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        n += 1
        exp.Next()
    return n


def mesh_shape(shape, diag):
    # Parts with over a thousand small faces (perforated sheet, mesh, knurling) get a coarser angular
    # tolerance: every hole would otherwise cost ~30 segments and the model.glb balloons.
    angular = 0.5 if _face_count(shape) > 1000 else 0.2
    BRepMesh_IncrementalMesh(shape, max(diag * 0.001, 0.01), False, angular, True)
    verts, faces, offset = [], [], 0
    exp = TopExp_Explorer(shape, TopAbs_FACE)
    while exp.More():
        face = _to_face(exp.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None:
            trsf = loc.Transformation()
            n = tri.NbNodes()
            for i in range(1, n + 1):
                p = tri.Node(i).Transformed(trsf)
                verts.append((p.X(), p.Y(), p.Z()))
            rev = face.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                faces.append((offset + a - 1, offset + c - 1, offset + b - 1) if rev else (offset + a - 1, offset + b - 1, offset + c - 1))
            offset += n
        exp.Next()
    return trimesh.Trimesh(np.array(verts, float).reshape(-1, 3), np.array(faces, int).reshape(-1, 3), process=False)


def _bbox(shape):
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box)
    return box


def find_contacts(leaves, diag):
    """Which parts touch. Uses mesh-based proximity on the triangulations made by mesh_shape(),
    which stays fast on gear teeth and bearings where exact B-rep distance can take minutes."""
    tol = max(diag * 0.001, 0.05)
    boxes = []
    for leaf in leaves:
        b = _bbox(leaf["shape"])
        b.Enlarge(tol)
        boxes.append(b)
    contacts = {i: set() for i in range(len(leaves))}
    for i, j in combinations(range(len(leaves)), 2):
        if boxes[i].IsOut(boxes[j]):
            continue
        prox = BRepExtrema_ShapeProximity(leaves[i]["shape"], leaves[j]["shape"], tol)
        prox.Perform()
        if prox.IsDone() and prox.OverlapSubShapes1().Size() > 0:
            contacts[i].add(j)
            contacts[j].add(i)
    return contacts


def long_axis(mesh):
    """Unit vector along the part's longest extent (principal axis of its vertices)."""
    pts = np.unique(np.asarray(mesh.vertices).round(6), axis=0)
    if len(pts) < 3:
        return np.array([0.0, 0.0, 1.0])
    _, _, vt = np.linalg.svd(pts - pts.mean(axis=0), full_matrices=False)
    axis = vt[0]
    axis[np.abs(axis) < 1e-6] = 0.0
    return axis / np.linalg.norm(axis)


def convert(project):
    files = project.step_files()
    if not files:
        raise SystemExit(f"No .step/.stp files in {project.input}")
    leaves = []
    for f in files:
        for leaf in read_step(f):
            leaf["source"] = f.name
            leaves.append(leaf)

    total = Bnd_Box()
    for leaf in leaves:
        BRepBndLib.Add_s(leaf["shape"], total)
    lo, hi = total.CornerMin(), total.CornerMax()
    xmin, ymin, zmin, xmax, ymax, zmax = lo.X(), lo.Y(), lo.Z(), hi.X(), hi.Y(), hi.Z()
    diag = float(np.linalg.norm([xmax - xmin, ymax - ymin, zmax - zmin]))

    print(f"Meshing {len(leaves)} parts…")
    used, parts, scene = set(), [], trimesh.Scene()
    for idx, leaf in enumerate(leaves):
        pid = base = slug(leaf["name"])[:48]  # Blender object names max out at 63 chars
        k = 2
        while pid in used:
            pid, k = f"{base}_{k}", k + 1
        used.add(pid)
        mesh = mesh_shape(leaf["shape"], diag)
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(leaf["shape"], props)
        rgba = leaf["color"] or (*PALETTE[idx % len(PALETTE)], 1.0)
        color, opacity = rgba[:3], round(float(rgba[3]), 3)
        lo, hi = mesh.bounds if len(mesh.vertices) else (np.zeros(3), np.zeros(3))
        parts.append(
            {
                "id": pid,
                "name": leaf["name"],
                "proto": leaf["proto"],
                "path": leaf["path"],
                "source": leaf["source"],
                "color": [round(c, 4) for c in color],
                "opacity": opacity,
                "volume_mm3": round(abs(props.Mass()), 2),
                "bbox_min": [round(v, 3) for v in lo],
                "bbox_max": [round(v, 3) for v in hi],
                "center": [round(v, 3) for v in (lo + hi) / 2],
                "centroid": [round(v, 3) for v in (lambda c: (c.X(), c.Y(), c.Z()))(props.CentreOfMass())],
                "size": [round(v, 3) for v in hi - lo],
                "long_axis": [round(v, 4) for v in long_axis(mesh)] if len(mesh.vertices) else [0, 0, 1],
                "fastener_by_name": bool(FASTENER_RE.search(f"{leaf['name']} {leaf['proto']}")),
                "triangles": int(len(mesh.faces)),
            }
        )
        # glTF: Y-up, metres.
        gm = mesh.copy()
        gm.vertices = np.column_stack([gm.vertices[:, 0], gm.vertices[:, 2], -gm.vertices[:, 1]]) / 1000.0
        gm.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                name=pid, baseColorFactor=[*(int(c * 255) for c in color), int(opacity * 255)], metallicFactor=0.1,
                roughnessFactor=0.55, alphaMode="BLEND" if opacity < 1 else "OPAQUE", doubleSided=opacity < 1,
            )
        )
        scene.add_geometry(gm, node_name=pid, geom_name=pid)

    print("Finding contacts…")
    contacts = find_contacts(leaves, diag)

    # A part-file name shared by differently shaped parts is an exporter placeholder
    # (e.g. "Open CASCADE STEP translator"): fall back to the instance name.
    shapes_per_proto = {}
    for p in parts:
        shapes_per_proto.setdefault(p["proto"], set()).add(round(p["volume_mm3"]))
    for p in parts:
        p["named"] = len(shapes_per_proto[p["proto"]]) == 1 and not p["proto"].startswith("Part ")
        if len(shapes_per_proto[p["proto"]]) > 1:
            p["proto"] = p["name"].split(":")[0]

    # Family = identical parts (same part file, or same geometry when unnamed) so steps can say "2x".
    max_vol = max(p["volume_mm3"] for p in parts) or 1
    for i, p in enumerate(parts):
        p["contacts"] = sorted(parts[j]["id"] for j in contacts[i])
        geom = f"{round(p['volume_mm3'])}:" + "x".join(str(round(v, 1)) for v in sorted(p["size"]))
        p["family"] = (slug(p["proto"]) + "@" + geom) if p["named"] else ("geom@" + geom)
        small = p["volume_mm3"] < max_vol * 0.02
        dims = sorted(p["size"])
        slender = dims[2] >= 1.8 * dims[1] and dims[1] <= 1.3 * dims[0]  # bolt/pin/screw shaped
        p["kind"] = "fastener" if small and (p["fastener_by_name"] or slender) else "part"
    counts = {}
    for p in parts:
        counts[p["family"]] = counts.get(p["family"], 0) + 1
    for p in parts:
        p["family_count"] = counts[p["family"]]
        if p["kind"] == "fastener" and not p["fastener_by_name"] and p["family_count"] < 2:
            p["kind"] = "part"  # a one-off slender part is more likely a pin/rod than a fastener

    project.build.mkdir(parents=True, exist_ok=True)
    scene.export(project.model_glb, include_normals=True)
    write_json(
        project.parts_json,
        {
            "units": "mm",
            "up": "+z",
            "sources": [f.name for f in files],
            "bbox_min": [xmin, ymin, zmin],
            "bbox_max": [xmax, ymax, zmax],
            "diagonal_mm": round(diag, 3),
            "parts": parts,
        },
    )
    print(f"Wrote {project.model_glb.name} and {project.parts_json.name}: {len(parts)} parts")
    return parts
