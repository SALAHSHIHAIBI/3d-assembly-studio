"""Small solid-modelling helpers on OpenCASCADE (OCP), plus an XCAF assembly writer that exports a
named, coloured STEP assembly with sub-assemblies and transparency, like a CAD system does.

Units are mm, Z is up. Shapes are built at the origin and placed with `at(...)` locations.
"""
import math

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder,
                             BRepPrimAPI_MakePrism, BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeTorus)
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_ColorRGBA, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool

X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


# ---------------------------------------------------------------- primitives

def box(x, y, z, dx, dy, dz):
    """Box from corner (x, y, z) with sizes (dx, dy, dz)."""
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()


def cbox(cx, cy, cz, dx, dy, dz):
    """Box centred on (cx, cy, cz)."""
    return box(cx - dx / 2, cy - dy / 2, cz - dz / 2, dx, dy, dz)


def cyl(p=(0, 0, 0), d=Z, r=1.0, h=1.0):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), r, h).Shape()


def cone(p=(0, 0, 0), d=Z, r1=1.0, r2=0.0, h=1.0):
    return BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), r1, r2, h).Shape()


def sphere(p=(0, 0, 0), r=1.0):
    return BRepPrimAPI_MakeSphere(gp_Pnt(*p), r).Shape()


def torus(p=(0, 0, 0), d=Z, r1=10.0, r2=2.0):
    return BRepPrimAPI_MakeTorus(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), r1, r2).Shape()


def prism(points, h, z0=0.0):
    """Extrude a closed XY polygon (list of (x, y)) along +Z from z0 by h."""
    poly = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        poly.Add(gp_Pnt(x, y, z0))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, h)).Shape()


def ngon(n, r, rot=0.0):
    return [(r * math.cos(rot + 2 * math.pi * i / n), r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]


def hexagon(af):
    """Hexagon points with across-flats `af` (flats parallel to X)."""
    return ngon(6, af / math.sqrt(3), math.pi / 6)


def fuse(*shapes):
    shapes = [s for s in shapes if s is not None]
    out = shapes[0]
    for s in shapes[1:]:
        out = BRepAlgoAPI_Fuse(out, s).Shape()
    return out


def cut(a, *tools):
    for t in tools:
        if t is not None:
            a = BRepAlgoAPI_Cut(a, t).Shape()
    return a


def shell_box(dx, dy, dz, wall, open_face="+z"):
    """Hollow box (corner at origin) with one open face: '+z', '-y', ..."""
    outer = box(0, 0, 0, dx, dy, dz)
    ax, sign = "xyz".index(open_face[1]), open_face[0]
    lo = [wall, wall, wall]
    size = [dx - 2 * wall, dy - 2 * wall, dz - 2 * wall]
    if sign == "+":
        size[ax] += wall + 1
    else:
        lo[ax] -= wall + 1
        size[ax] += wall + 1
    return cut(outer, box(*lo, *size))


def tube(points, r):
    """A rigid cable/hose: cylinders along a polyline, with spheres at the bends."""
    parts = []
    for a, b in zip(points, points[1:]):
        v = [b[i] - a[i] for i in range(3)]
        n = math.sqrt(sum(c * c for c in v))
        if n > 1e-6:
            parts.append(cyl(a, tuple(c / n for c in v), r, n))
    parts += [sphere(p, r) for p in points[1:-1]]
    return fuse(*parts)


# ---------------------------------------------------------------- placement

def trsf(x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    """Rotate about X, then Y, then Z (degrees, about the origin), then translate."""
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, z))
    for axis, deg in ((Z, rz), (Y, ry), (X, rx)):
        if deg:
            r = gp_Trsf()
            r.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*axis)), math.radians(deg))
            t.Multiply(r)
    return t


def at(x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    return TopLoc_Location(trsf(x, y, z, rx, ry, rz))


def moved(shape, x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0):
    """A transformed copy of the geometry itself (for modelling, not placement)."""
    return BRepBuilderAPI_Transform(shape, trsf(x, y, z, rx, ry, rz), True).Shape()


# ---------------------------------------------------------------- assembly writer

class Assembly:
    """Builds an XCAF document: part prototypes (shared geometry, colour, optional opacity) and
    named instances inside named sub-assemblies, then writes AP214 STEP."""

    def __init__(self, name):
        self.doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
        self.st = XCAFDoc_DocumentTool.ShapeTool_s(self.doc.Main())
        self.ct = XCAFDoc_DocumentTool.ColorTool_s(self.doc.Main())
        self.root = self._named(self.st.NewShape(), name)
        self.protos, self.counts, self.subs = {}, {}, {}

    @staticmethod
    def _named(label, name):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
        return label

    def proto(self, name, make, rgb, opacity=1.0):
        """Register a part once (by name); `make` builds the shape on first use."""
        if name not in self.protos:
            label = self._named(self.st.AddShape(make(), False), name)
            color = Quantity_Color(*rgb, Quantity_TOC_RGB)
            if opacity < 1.0:
                self.ct.SetColor(label, Quantity_ColorRGBA(color, opacity), XCAFDoc_ColorSurf)
            else:
                self.ct.SetColor(label, color, XCAFDoc_ColorSurf)
            self.protos[name] = label
        return self.protos[name]

    def sub(self, name):
        """A named sub-assembly (created on first use), placed at the origin of the root."""
        if name not in self.subs:
            self.subs[name] = self._named(self.st.NewShape(), name)
        return self.subs[name]

    def add(self, sub, proto_name, loc, instance=None):
        n = self.counts.get(proto_name, 0) + 1
        self.counts[proto_name] = n
        comp = self.st.AddComponent(self.sub(sub) if isinstance(sub, str) else sub, self.protos[proto_name], loc)
        self._named(comp, instance or f"{proto_name}:{n}")
        return comp

    def write(self, path):
        for name, label in self.subs.items():
            comp = self.st.AddComponent(self.root, label, TopLoc_Location())
            self._named(comp, name)
        self.st.UpdateAssemblies()
        writer = STEPCAFControl_Writer()
        writer.SetNameMode(True)
        writer.SetColorMode(True)
        writer.Transfer(self.doc, STEPControl_AsIs)
        if writer.Write(str(path)) != IFSelect_RetDone:
            raise SystemExit(f"Failed to write {path}")
        return sum(self.counts.values())
