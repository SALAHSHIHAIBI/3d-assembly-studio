"""Build the interactive 3D viewer: one self-contained HTML file (model and steps embedded),
so it can be opened offline, emailed or hosted anywhere."""
import base64
import json

from common import ROOT, read_json

TEMPLATE = ROOT / "viewer" / "template.html"


def build_viewer(project):
    resolved = read_json(project.resolved_json)
    parts = read_json(project.parts_json)["parts"]
    data = {
        "title": resolved["title"],
        "camera": resolved["camera"],
        "steps": resolved["steps"],
        "parts": [{k: p[k] for k in ("id", "name", "proto", "kind", "family")} for p in parts],
        "glb": base64.b64encode(project.model_glb.read_bytes()).decode("ascii"),
    }
    payload = json.dumps(data).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("/*__DATA__*/", f"window.ASM = {payload};").replace("__TITLE__", _esc(resolved["title"]))
    out = project.build / "viewer.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote viewer.html ({out.stat().st_size / 1e6:.1f} MB)")
    return out


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
