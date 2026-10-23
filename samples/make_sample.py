"""Generate a small test assembly (shaft on two pillow blocks) as a named, coloured STEP file.

Used to test the pipeline without needing a designer's files:
    uv run python samples/make_sample.py samples/pillow_block.step
"""
import sys

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFDoc import XCAFDoc_ColorGen, XCAFDoc_DocumentTool


def box(x, y, z, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()


def cyl(p, d, r, h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*d)), r, h).Shape()


def cut(a, b):
    return BRepAlgoAPI_Cut(a, b).Shape()


def fuse(a, b):
    return BRepAlgoAPI_Fuse(a, b).Shape()


def build_parts():
    # All dimensions in mm. Z is up. Shaft runs along X at height 50.
    plate = box(-100, -60, 0, 200, 120, 10)
    for x in (-87, -23, 23, 87):
        plate = cut(plate, cyl((x, 0, -1), (0, 0, 1), 3, 12))

    block = box(-15, -30, 0, 30, 60, 40)
    block = fuse(block, cyl((-15, 0, 40), (1, 0, 0), 22, 30))
    block = cut(block, cyl((-16, 0, 40), (1, 0, 0), 12.5, 32))
    flange = box(-40, -30, 0, 80, 60, 8)
    block = fuse(block, flange)
    for x in (-32, 32):
        block = cut(block, cyl((x, 0, -1), (0, 0, 1), 3.2, 10))

    shaft = cyl((-130, 0, 50), (1, 0, 0), 12.5, 260)
    collar = cut(cyl((0, 0, 0), (1, 0, 0), 20, 10), cyl((-1, 0, 0), (1, 0, 0), 12.5, 12))
    pulley = cut(
        fuse(cyl((0, 0, 0), (1, 0, 0), 45, 20), cyl((-5, 0, 0), (1, 0, 0), 25, 30)),
        cyl((-6, 0, 0), (1, 0, 0), 12.5, 32),
    )
    bolt = fuse(cyl((0, 0, 0), (0, 0, 1), 3, 20), cyl((0, 0, 20), (0, 0, 1), 5.5, 4))
    return plate, block, shaft, collar, pulley, bolt


def move(x, y, z):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(x, y, z))
    return TopLoc_Location(t)


def main(out):
    plate, block, shaft, collar, pulley, bolt = build_parts()

    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def proto(shape, name, rgb):
        label = st.AddShape(shape, False)
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(name))
        ct.SetColor(label, Quantity_Color(*rgb, Quantity_TOC_RGB), XCAFDoc_ColorGen)
        return label

    p_plate = proto(plate, "Base Plate", (0.45, 0.47, 0.5))
    p_block = proto(block, "Pillow Block", (0.2, 0.35, 0.6))
    p_shaft = proto(shaft, "Drive Shaft", (0.75, 0.75, 0.78))
    p_collar = proto(collar, "Shaft Collar", (0.15, 0.15, 0.15))
    p_pulley = proto(pulley, "Pulley", (0.8, 0.5, 0.15))
    p_bolt = proto(bolt, "M6x20 Socket Bolt", (0.1, 0.1, 0.1))

    asm = st.NewShape()
    TDataStd_Name.Set_s(asm, TCollection_ExtendedString("Pillow Block Shaft Assembly"))

    def add(proto_label, loc, name):
        comp = st.AddComponent(asm, proto_label, loc)
        TDataStd_Name.Set_s(comp, TCollection_ExtendedString(name))

    add(p_plate, move(0, 0, 0), "Base Plate")
    add(p_block, move(-55, 0, 10), "Pillow Block:1")
    add(p_block, move(55, 0, 10), "Pillow Block:2")
    for i, x in enumerate((-87, -23, 23, 87), 1):
        add(p_bolt, move(x, 0, -2), f"M6x20 Socket Bolt:{i}")
    add(p_shaft, move(0, 0, 0), "Drive Shaft")
    add(p_collar, move(-80, 0, 50), "Shaft Collar:1")
    add(p_collar, move(70, 0, 50), "Shaft Collar:2")
    add(p_pulley, move(105, 0, 50), "Pulley")
    st.UpdateAssemblies()

    writer = STEPCAFControl_Writer()
    writer.SetNameMode(True)
    writer.SetColorMode(True)
    writer.Transfer(doc, STEPControl_AsIs)
    if writer.Write(out) != IFSelect_RetDone:
        sys.exit(f"Failed to write {out}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples/pillow_block.step")
