"""Build the printable assembly instructions: one self-contained HTML file with every image
embedded. Print it to PDF from any browser.

A project may also have its own hand-written how-to-use page (projects/<name>/how-to-use.html, e.g. a
3D demonstration of a person using the finished thing, loading model.glb). It is copied into build/
with model.glb embedded (where it has a `/*__MODEL_GLB__*/` placeholder, read as window.ASM_MODEL), so it
works opened straight from disk, and linked from the instructions."""
import base64
import html
import io

from PIL import Image

from common import read_json


def _img(path, max_w=1400):
    """Embed an image as a compact JPEG data URI."""
    if not path.exists():
        return ""
    im = Image.open(path).convert("RGB")
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _e(s):
    return html.escape(str(s or ""))


CSS = """
:root { --ink:#1d2025; --muted:#5d6470; --line:#e2e5ea; --accent:#ff6b00; --bg:#ffffff; --card:#ffffff;
        --chip:#f1f2f5; --warn-bg:#fff4e5; --warn-ink:#8a4b00; }
@media (prefers-color-scheme: dark) { :root:not([data-print]) { --ink:#e9ebef; --muted:#9aa2ad; --line:#2c3038;
        --bg:#15171b; --card:#1d2026; --chip:#272b33; --warn-bg:#3a2a14; --warn-ink:#ffc580; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
.wrap { max-width: 980px; margin: 0 auto; padding: 32px 16px 64px; }
h1 { font-size: 30px; margin: 0 0 4px; letter-spacing: -0.01em; }
.sub { color: var(--muted); }
.bar { display:flex; gap:8px; flex-wrap:wrap; margin: 16px 0 24px; }
.bar a, .bar button { font: inherit; text-decoration:none; color:var(--ink); background:var(--chip); border:1px solid var(--line);
  border-radius:8px; padding:7px 12px; cursor:pointer; }
.bar .primary { background: var(--accent); border-color: var(--accent); color:#fff; }
.hero { display:grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.hero img, .step img { width:100%; height:auto; display:block; border-radius:10px; background:#fff; border:1px solid var(--line); }
h2 { font-size: 20px; margin: 36px 0 12px; }
table { width:100%; border-collapse: collapse; }
td, th { border-bottom:1px solid var(--line); padding: 8px; text-align:left; vertical-align: middle; }
th { color: var(--muted); font-weight:600; font-size:13px; }
td.thumb img { width:72px; height:72px; object-fit:contain; background:#fff; border-radius:6px; border:1px solid var(--line); }
td.qty { font-weight:700; font-variant-numeric: tabular-nums; }
.tag { background:var(--chip); border-radius:999px; padding:1px 8px; font-size:12px; color:var(--muted); }
.step { display:grid; grid-template-columns: 3fr 2fr; gap: 20px; padding: 20px 0; border-top:1px solid var(--line); break-inside: avoid; }
.num { display:inline-grid; place-items:center; width:32px; height:32px; border-radius:50%; background:var(--ink); color:var(--bg); font-weight:700; margin-right:8px; }
.step h3 { display:flex; align-items:center; font-size:18px; margin: 0 0 10px; }
.chips { display:flex; flex-wrap:wrap; gap:6px; margin: 8px 0; }
.chip { background:var(--chip); border-radius:999px; padding:2px 10px; font-size:13px; }
.note { background:var(--warn-bg); color:var(--warn-ink); border-radius:8px; padding:8px 10px; margin-top:10px; }
.tools { color: var(--muted); font-size: 14px; margin-top: 8px; }
.usage { display:grid; grid-template-columns: 2fr 3fr; gap: 20px; break-inside: avoid; }
.usage img { width:100%; height:auto; display:block; border-radius:10px; background:#fff; border:1px solid var(--line); }
.usage ol { margin:0; padding-left: 22px; }
.usage li { margin: 0 0 8px; padding-left: 4px; }
.usage li::marker { color: var(--accent); font-weight:700; }
a.demo { display:inline-block; margin-top:10px; color:var(--accent); font-weight:600; }
video { width:100%; border-radius:10px; border:1px solid var(--line); background:#fff; }
@media (max-width: 700px) { .hero, .step, .usage { grid-template-columns: 1fr; } }
@media print { .bar, .noprint { display:none; } .wrap { padding: 0; max-width:none; } h2 { break-before: auto; }
  body { background:#fff; color:#000; } .step { grid-template-columns: 3fr 2fr; } }
"""


def build_instructions(project):
    resolved = read_json(project.resolved_json)
    parts = {p["id"]: p for p in read_json(project.parts_json)["parts"]}
    index_path = project.parts_dir / "index.json"
    families = read_json(index_path) if index_path.exists() else []
    title = resolved["title"]

    rows = []
    for fam in sorted(families, key=lambda f: (f["kind"] == "fastener", f["name"])):
        rows.append(
            f"<tr><td class='thumb'><img alt='' src='{_img(project.parts_dir / fam['image'], 200)}'></td>"
            f"<td>{_e(fam['name'])} <span class='tag'>{_e(fam['kind'])}</span></td><td class='qty'>{fam['count']}</td></tr>"
        )

    tools = sorted({t for s in resolved["steps"] for t in s["tools"]})
    steps_html = []
    for s in resolved["steps"]:
        counts = {}
        for pid in s["parts"]:
            name = parts[pid]["proto"] or parts[pid]["name"]
            counts[name] = counts.get(name, 0) + 1
        chips = "".join(f"<span class='chip'>{(str(c) + '× ') if c > 1 else ''}{_e(n)}</span>" for n, c in counts.items())
        img = _img(project.steps_dir / f"step_{s['index']:02d}.png")
        steps_html.append(
            "<section class='step'>"
            f"<div>{'<img alt=\"Step ' + str(s['index']) + '\" src=\"' + img + '\">' if img else ''}</div>"
            f"<div><h3><span class='num'>{s['index']}</span>{_e(s['title'])}</h3>"
            f"{'<p>' + _e(s['text']) + '</p>' if s['text'] else ''}"
            f"<div class='chips'>{chips}</div>"
            f"{'<div class=\"tools\">Tools: ' + _e(', '.join(s['tools'])) + '</div>' if s['tools'] else ''}"
            f"{'<div class=\"note\">' + _e(s['note']) + '</div>' if s['note'] else ''}"
            "</div></section>"
        )

    demo = project.dir / "how-to-use.html"
    if demo.exists():
        page = demo.read_text(encoding="utf-8")
        if project.model_glb.exists():
            uri = "data:model/gltf-binary;base64," + base64.b64encode(project.model_glb.read_bytes()).decode("ascii")
            page = page.replace("/*__MODEL_GLB__*/", f'window.ASM_MODEL = "{uri}";')
        (project.build / "how-to-use.html").write_text(page, encoding="utf-8")
    has_demo = demo.exists()
    demo_link = "<a class='demo' href='how-to-use.html'>Watch it being used (3D demonstration)</a>" if has_demo else ""
    usage_html = ""
    usage = resolved.get("usage")
    if usage:
        img = project.build / "overview" / "usage.png"
        img = _img(img if img.exists() else project.build / "overview" / "assembled.png")
        items = "".join(f"<li>{_e(t)}</li>" for t in usage["steps"])
        note = f"<div class='note'>{_e(usage['note'])}</div>" if usage["note"] else ""
        usage_html = (f"<h2 id='usage'>{_e(usage['title'])}</h2><section class='usage'>"
                      f"<div><img alt='{_e(title)}, ready to use' src='{img}'>{demo_link}</div><div><ol>{items}</ol>{note}</div></section>")
    elif has_demo:
        usage_html = f"<h2 id='usage'>How to use it</h2><p>{demo_link}</p>"

    has_video = (project.build / "animation.mp4").exists()
    has_viewer = (project.build / "viewer.html").exists()
    extras = "".join(f'<a href="{f}">{label}</a>' for f, label in (
        ("presentation.html", "Narrated presentation"), ("video.mp4", "Presentation video"),
        ("slides.pptx", "Slides (PowerPoint)"), ("slides.pdf", "Slides (PDF)"))
        if (project.build / f).exists())
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)} · Assembly Instructions</title><style>{CSS}</style></head>
<body><div class="wrap">
<h1>{_e(title)}</h1>
<div class="sub">Assembly instructions · {len(resolved['steps'])} steps · {len(parts)} parts</div>
<div class="bar">
  <button class="primary" onclick="document.documentElement.dataset.print=1;print();delete document.documentElement.dataset.print">Print / save as PDF</button>
  {'<a href="how-to-use.html">How to use it (3D demonstration)</a>' if has_demo else ''}
  {'<a href="viewer.html">Open 3D viewer</a>' if has_viewer else ''}
  {'<a href="#video">Watch animation</a>' if has_video else ''}
  {extras}
</div>
<div class="hero">
  <img alt="Assembled" src="{_img(project.build / 'overview' / 'assembled.png')}">
  <img alt="Exploded view" src="{_img(project.build / 'overview' / 'exploded.png')}">
</div>
<h2>Parts</h2>
<table><thead><tr><th></th><th>Part</th><th>Qty</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
{('<h2>Tools needed</h2><div class="chips">' + ''.join(f"<span class='chip'>{_e(t)}</span>" for t in tools) + '</div>') if tools else ''}
<h2>Steps</h2>
{''.join(steps_html)}
{usage_html}
{'<h2 id="video" class="noprint">Animation</h2><video class="noprint" src="animation.mp4" controls playsinline></video>' if has_video else ''}
</div></body></html>"""
    out = project.build / "instructions.html"
    out.write_text(doc, encoding="utf-8")
    print(f"Wrote instructions.html ({out.stat().st_size / 1e6:.1f} MB)")
    return out
