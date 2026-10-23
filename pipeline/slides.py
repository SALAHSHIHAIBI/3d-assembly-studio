"""Build a slide deck from a built project: build/slides.pptx (editable PowerPoint) plus
build/slides.pdf and build/slides/slide_NN.png (the same slides as images, for anyone without
PowerPoint and for checking the layout).

Every slide is described once as a list of shapes in inches on a 13.33 x 7.5 in (16:9) page;
to_pptx() and to_png() draw that same list. Text is measured with Arial in Pillow before it is
placed, and shrunk (never below MIN_PT) if it would overflow its box.
"""
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from common import font, read_json, wrap

W, H = 13.333, 7.5
PX = 144                      # preview pixels per inch (1920 x 1080)
LINE = 1.2                    # line height as a multiple of the font size (both renderers)
MIN_PT = 12

INK, MUTED, LINE_C = "1D2025", "5D6470", "E2E5EA"
DARK, ON_DARK, ON_DARK_MUTED = "1D2025", "FFFFFF", "AEB4BE"
ACCENT, CARD, WHITE = "FF6B00", "F1F2F5", "FFFFFF"
WARN_BG, WARN_INK = "FFF4E5", "8A4B00"


@dataclass
class Para:
    text: str
    pt: float
    bold: bool = False
    color: str = INK
    after: float = 0          # space after, in points


@dataclass
class Text:
    x: float
    y: float
    w: float
    h: float
    paras: list
    align: str = "left"       # left | center
    valign: str = "top"       # top | middle | bottom
    name: str = "Text"
    min_pt: float = MIN_PT


@dataclass
class Box:
    x: float
    y: float
    w: float
    h: float
    fill: str = None
    line: str = None
    radius: float = 0         # inches
    oval: bool = False
    name: str = "Shape"


@dataclass
class Pic:
    path: object
    x: float
    y: float
    w: float
    h: float
    alt: str = ""
    name: str = "Picture"


@dataclass
class Slide:
    items: list = field(default_factory=list)
    bg: str = WHITE
    notes: str = ""


# ---------------------------------------------------------------- measuring

def _lines(p, w_in):
    return wrap(p.text, font(round(p.pt * 2), p.bold), w_in * PX)


def text_height(paras, w_in):
    """Height in inches of the paragraphs wrapped to w_in."""
    pts = sum(len(_lines(p, w_in)) * p.pt * LINE + p.after for p in paras)
    return pts / 72


def fit(t: Text):
    """Shrink the text's font sizes until it fits its box. Returns a warning or None."""
    while text_height(t.paras, t.w) > t.h:
        if min(p.pt for p in t.paras) <= t.min_pt:
            return f"text overflows its box: {t.paras[0].text[:50]!r}"
        for p in t.paras:
            p.pt = max(t.min_pt, p.pt - 1)
            p.after = min(p.after, p.pt * 0.6)
    return None


def trimmed(path, out_dir, pad=0.06):
    """Copy of a white-background render cropped to its content (part thumbnails have wide margins)."""
    out = out_dir / f"trim_{path.name}"
    if not out.exists():
        with Image.open(path) as src:
            im = src.convert("RGB")
        box = Image.eval(im, lambda v: 255 - v).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
        if box:
            m = round(max(box[2] - box[0], box[3] - box[1]) * pad)
            im = im.crop((max(0, box[0] - m), max(0, box[1] - m), min(im.width, box[2] + m), min(im.height, box[3] + m)))
        im.save(out)
    return out


def contain(path, w, h):
    """Size (w, h) in inches of the image fitted inside a w x h box."""
    with Image.open(path) as im:
        ar = im.width / im.height
    return (w, w / ar) if w / h < ar else (h * ar, h)


# ---------------------------------------------------------------- PNG preview

def _rgb(hexcol):
    return tuple(int(hexcol[i:i + 2], 16) for i in (0, 2, 4))


def to_png(slide, path):
    im = Image.new("RGB", (round(W * PX), round(H * PX)), _rgb(slide.bg))
    d = ImageDraw.Draw(im)
    px = lambda v: round(v * PX)  # noqa: E731
    for it in slide.items:
        if isinstance(it, Box):
            xy = (px(it.x), px(it.y), px(it.x + it.w), px(it.y + it.h))
            fill = _rgb(it.fill) if it.fill else None
            outline = _rgb(it.line) if it.line else None
            if it.oval:
                d.ellipse(xy, fill=fill, outline=outline, width=2)
            else:
                d.rounded_rectangle(xy, radius=px(it.radius), fill=fill, outline=outline, width=2)
        elif isinstance(it, Pic):
            w, h = contain(it.path, it.w, it.h)
            x, y = it.x + (it.w - w) / 2, it.y + (it.h - h) / 2
            with Image.open(it.path) as src:
                pic = src.convert("RGBA").resize((px(w), px(h)), Image.LANCZOS)
            im.paste(pic, (px(x), px(y)), pic)
        elif isinstance(it, Text):
            blocks = [(p, _lines(p, it.w)) for p in it.paras]
            total = text_height(it.paras, it.w)
            y = it.y + {"top": 0, "middle": (it.h - total) / 2, "bottom": it.h - total}[it.valign]
            for p, lines in blocks:
                fnt = font(round(p.pt * 2), p.bold)
                lh = p.pt * LINE / 72
                for ln in lines:
                    x = it.x if it.align == "left" else it.x + (it.w - fnt.getlength(ln) / PX) / 2
                    # centre the glyphs in the line box, as PowerPoint does with exact spacing
                    d.text((px(x), px(y + lh / 2)), ln, font=fnt, fill=_rgb(p.color), anchor="lm")
                    y += lh
                y += p.after / 72
    im.save(path)
    return im


# ---------------------------------------------------------------- PowerPoint

def _compact(path, cache):
    """JPEG copy of an opaque render (a quarter of the PNG's size in the deck); PNG kept if it has transparency."""
    out = cache / f"{path.stem}.jpg"
    if not out.exists():
        with Image.open(path) as im:
            if im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 255:
                return path
            im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    return out


def to_pptx(slides, path, title, cache):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    prs.core_properties.title = title
    blank = prs.slide_layouts[6]
    anchors = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}

    for sl in slides:
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(sl.bg)
        for it in sl.items:
            if isinstance(it, Box):
                kind = MSO_SHAPE.OVAL if it.oval else MSO_SHAPE.ROUNDED_RECTANGLE if it.radius else MSO_SHAPE.RECTANGLE
                shp = s.shapes.add_shape(kind, Inches(it.x), Inches(it.y), Inches(it.w), Inches(it.h))
                shp.name = it.name
                if kind == MSO_SHAPE.ROUNDED_RECTANGLE:
                    shp.adjustments[0] = min(0.5, it.radius / min(it.w, it.h))
                if it.fill:
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = RGBColor.from_string(it.fill)
                else:
                    shp.fill.background()
                if it.line:
                    shp.line.color.rgb = RGBColor.from_string(it.line)
                    shp.line.width = Pt(1)
                else:
                    shp.line.fill.background()
                shp.shadow.inherit = False
            elif isinstance(it, Pic):
                w, h = contain(it.path, it.w, it.h)
                pic = s.shapes.add_picture(str(_compact(it.path, cache)), Inches(it.x + (it.w - w) / 2), Inches(it.y + (it.h - h) / 2),
                                           Emu(Inches(w)), Emu(Inches(h)))
                pic.name = it.name
                pic._element.nvPicPr.cNvPr.set("descr", it.alt)
            elif isinstance(it, Text):
                tb = s.shapes.add_textbox(Inches(it.x), Inches(it.y), Inches(it.w), Inches(it.h))
                tb.name = it.name
                tf = tb.text_frame
                tf.word_wrap = True
                tf.auto_size = MSO_AUTO_SIZE.NONE
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                tf.vertical_anchor = anchors[it.valign]
                for i, p in enumerate(it.paras):
                    para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    para.alignment = PP_ALIGN.CENTER if it.align == "center" else PP_ALIGN.LEFT
                    para.line_spacing = Pt(p.pt * LINE)
                    para.space_after = Pt(p.after)
                    run = para.add_run()
                    run.text = p.text
                    run.font.name = "Arial"
                    run.font.size = Pt(p.pt)
                    run.font.bold = p.bold
                    run.font.color.rgb = RGBColor.from_string(p.color)
        if sl.notes:
            s.notes_slide.notes_text_frame.text = sl.notes
    prs.save(str(path))


# ---------------------------------------------------------------- the deck

def _image_card(items, path, x, y, w, h, alt, pad=0.25):
    items.append(Box(x, y, w, h, fill=WHITE, radius=0.18, name="Image card"))
    items.append(Pic(path, x + pad, y + pad, w - 2 * pad, h - 2 * pad, alt=alt))


def _title(items, text, x=0.5, w=12.33):
    items.append(Text(x, 0.4, w, 0.75, [Para(text, 34, True)], valign="middle", name="Title", min_pt=24))


def _footer(items, text, dark=False):
    items.append(Text(0.5, 6.98, 12.33, 0.25, [Para(text, 11, False, ON_DARK_MUTED if dark else MUTED)],
                      name="Footer", min_pt=10))


def _counts(step, parts):
    counts = {}
    for pid in step["parts"]:
        p = parts[pid]
        key = p["proto"] or p["name"]
        counts.setdefault(key, [0, pid])[0] += 1
    return counts


def _fitted(sl):
    for it in sl.items:
        if isinstance(it, Text):
            fit(it)
    return sl


def title_slide(project, resolved, parts):
    """Opening slide (also the video's title card)."""
    title, credit = resolved["title"], resolved.get("credit", "")
    summary = f"{len(resolved['steps'])} steps · {len(parts)} parts"
    sl = Slide(bg=DARK, notes=f"{title}: {summary}.")
    _image_card(sl.items, project.build / "overview" / "assembled.png", 6.35, 0.75, 6.48, 6.0, f"{title}, assembled")
    sl.items.append(Text(0.5, 2.0, 5.5, 2.9, [
        Para("Assembly instructions", 20, True, ACCENT, after=10),
        Para(title, 44, True, ON_DARK, after=14),
        Para(summary, 18, False, ON_DARK_MUTED),
    ], valign="middle", name="Title", min_pt=16))
    if credit:
        sl.items.append(Text(0.5, 6.2, 5.5, 0.55, [Para(credit, 11, False, ON_DARK_MUTED)], valign="bottom",
                             name="Credit", min_pt=10))
    return _fitted(sl)


def done_slide(project, resolved, parts):
    """Closing slide (also the video's end card)."""
    title = resolved["title"]
    sl = Slide(bg=DARK)
    _image_card(sl.items, project.build / "overview" / "assembled.png", 6.35, 0.75, 6.48, 6.0, f"{title}, complete")
    sl.items.append(Text(0.5, 2.3, 5.5, 2.4, [
        Para("Assembly complete", 40, True, ON_DARK, after=12),
        Para(f"All {len(parts)} parts of the {title} are in place.", 18, False, ON_DARK_MUTED),
    ], valign="middle", name="Title", min_pt=16))
    return _fitted(sl)


def usage_slide(project, usage, title):
    """How to use the finished thing: a picture of it and numbered instructions (steps.yaml `usage:`)."""
    sl = Slide(notes=" ".join(usage["steps"]) + (" Note: " + usage["note"] if usage["note"] else ""))
    _title(sl.items, usage["title"])
    img = project.build / "overview" / "usage.png"
    _image_card(sl.items, img if img.exists() else project.build / "overview" / "assembled.png",
                0.5, 1.35, 5.3, 5.48, f"{title}, ready to use", pad=0.1)
    sl.items[-2].line = LINE_C
    x, w, top, bottom = 6.15, 6.68, 1.35, 6.83
    note = None
    note_h = 0
    if usage["note"]:
        note = Text(x + 0.2, 0, w - 0.4, 0, [Para(usage["note"], 14, False, WARN_INK)], name="Note", min_pt=11)
        note_h = min(text_height(note.paras, note.w) + 0.36, 1.6)
    avail = bottom - top - (note_h + 0.2 if note else 0)
    pt, num = 16, 0.42
    while pt > 11:                          # one size for every item, as large as fits
        hs = [max(num, text_height([Para(t, pt)], w - num - 0.18)) for t in usage["steps"]]
        gap = min(0.16, (avail - sum(hs)) / max(1, len(hs) - 1))
        if sum(hs) + gap * (len(hs) - 1) <= avail and gap >= 0.06:
            break
        pt -= 1
    y = top
    for i, (t, h) in enumerate(zip(usage["steps"], hs), 1):
        sl.items.append(Box(x, y + 0.02, num - 0.04, num - 0.04, fill=ACCENT, oval=True, name="Number"))
        sl.items.append(Text(x, y + 0.02, num - 0.04, num - 0.04, [Para(str(i), 13, True, WHITE)], align="center",
                             valign="middle", name="Number text", min_pt=10))
        sl.items.append(Text(x + num + 0.18, y, w - num - 0.18, h, [Para(t, pt)], name="Instruction", min_pt=11))
        y += h + gap
    if note:
        sl.items.append(Box(x, bottom - note_h, w, note_h, fill=WARN_BG, radius=0.1, name="Note box"))
        note.y, note.h = bottom - note_h + 0.18, note_h - 0.36
        sl.items.append(note)
    _footer(sl.items, f"{title} · using it")
    return _fitted(sl)


def build_slides(project):
    resolved = read_json(project.resolved_json)
    parts = {p["id"]: p for p in read_json(project.parts_json)["parts"]}
    families = read_json(project.parts_dir / "index.json")
    fam_of = {pid: f for f in families for pid in f["ids"]}
    steps, title, credit = resolved["steps"], resolved["title"], resolved.get("credit", "")
    tools = sorted({t for s in steps for t in s["tools"]})
    overview = project.build / "overview"
    out_dir = project.build / "slides"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in [*out_dir.glob("*.png"), *out_dir.glob("*.jpg")]:
        old.unlink()
    thumb = lambda f: trimmed(project.parts_dir / f["image"], out_dir)  # noqa: E731
    slides = [title_slide(project, resolved, parts)]

    # 2. What you're building: exploded view, key numbers, tools
    sl = Slide()
    _title(sl.items, "What you're building")
    sl.items.append(Box(0.5, 1.35, 7.9, 5.45, fill=CARD, radius=0.18, name="Image card"))
    sl.items.append(Pic(overview / "exploded.png", 0.75, 1.55, 7.4, 5.05, alt=f"{title}, exploded view"))
    y = 1.35
    for num, label in ((len(steps), "steps"), (len(parts), "parts"), (len(families), "different part types")):
        sl.items.append(Text(8.85, y, 3.98, 0.85, [Para(str(num), 48, True, ACCENT)], valign="bottom", name="Stat"))
        sl.items.append(Text(8.85, y + 0.85, 3.98, 0.35, [Para(label, 16, False, MUTED)], name="Stat label"))
        y += 1.35
    tool_text = ", ".join(tools) if tools else "No special tools"
    sl.items.append(Text(8.85, y + 0.1, 3.98, 1.3, [Para("Tools", 20, True, after=4), Para(tool_text, 16)],
                         name="Tools", min_pt=10))
    _footer(sl.items, credit or title)
    slides.append(sl)

    # 3. Parts: a card per part type. Big parts lists use a denser grid for the parts and one
    #    list slide for the fasteners (like a bill of materials).
    fams = sorted(families, key=lambda f: (f["kind"] == "fastener", f["name"]))
    big = len(fams) > 15
    cards = [f for f in fams if f["kind"] != "fastener"] if big else fams
    listed = [f for f in fams if f["kind"] == "fastener"] if big else []
    cols, rows = (6, 4) if big else (5, 3)
    per = cols * rows
    pages = (len(cards) + per - 1) // per
    gap = 0.16
    cw, ch = (12.33 - (cols - 1) * gap) / cols, (5.42 - (rows - 1) * gap) / rows
    for page in range(pages):
        sl = Slide()
        _title(sl.items, "Parts" + (f" ({page + 1} of {pages})" if pages > 1 else ""))
        for i, f in enumerate(cards[page * per:(page + 1) * per]):
            cx, cy = 0.5 + (i % cols) * (cw + gap), 1.3 + (i // cols) * (ch + gap)
            sl.items.append(Box(cx, cy, cw, ch, fill=CARD, radius=0.12, name="Part card"))
            sl.items.append(Box(cx + 0.08, cy + 0.08, cw - 0.16, ch - 0.62, fill=WHITE, radius=0.08, name="Part image"))
            sl.items.append(Pic(thumb(f), cx + 0.15, cy + 0.13, cw - 0.3, ch - 0.72, alt=f["name"]))
            label = (f"{f['count']}× " if f["count"] > 1 else "") + f["name"]
            sl.items.append(Text(cx + 0.1, cy + ch - 0.52, cw - 0.2, 0.46, [Para(label, 12 if big else 13, True)],
                                 valign="middle", name="Part name", min_pt=9))
        _footer(sl.items, f"{title} · {len(parts)} parts in {len(families)} types")
        slides.append(sl)
    if listed:
        sl = Slide()
        _title(sl.items, f"Fasteners ({sum(f['count'] for f in listed)})")
        per_col = (len(listed) + 1) // 2
        rh = min(0.4, 5.42 / per_col)
        for i, f in enumerate(listed):
            cx, cy = 0.5 + (i // per_col) * 6.25, 1.3 + (i % per_col) * rh
            sl.items.append(Box(cx, cy + 0.03, rh - 0.06, rh - 0.06, fill=CARD, radius=0.05, name="Fastener thumb"))
            sl.items.append(Pic(thumb(f), cx + 0.03, cy + 0.06, rh - 0.12, rh - 0.12, alt=f["name"]))
            sl.items.append(Text(cx + rh + 0.1, cy, 0.7, rh, [Para(f"{f['count']}×", 14, True, ACCENT)], valign="middle",
                                 name="Quantity", min_pt=9))
            sl.items.append(Text(cx + rh + 0.85, cy, 5.0, rh, [Para(f["name"], 14)], valign="middle", name="Fastener",
                                 min_pt=9))
        _footer(sl.items, f"{title} · screws, nuts and other fasteners")
        slides.append(sl)

    # 4. One slide per step
    for s in steps:
        sl = Slide()
        n = s["index"]
        sl.items.append(Box(0.5, 0.42, 0.72, 0.72, fill=ACCENT, oval=True, name="Step number"))
        sl.items.append(Text(0.5, 0.42, 0.72, 0.72, [Para(str(n), 24, True, WHITE)], align="center",
                             valign="middle", name="Step number text", min_pt=14))
        _title(sl.items, s["title"], x=1.45, w=11.38)
        sl.items.append(Box(0.5, 1.4, 7.9, 5.43, line=LINE_C, radius=0.12, name="Image frame"))
        sl.items.append(Pic(project.steps_dir / f"step_{n:02d}.png", 0.6, 1.5, 7.7, 5.23, alt=f"Step {n}: {s['title']}"))

        x, w, y, bottom = 8.85, 3.98, 1.4, 6.83
        note_h = 0
        if s["note"]:
            note = Text(x + 0.2, 0, w - 0.4, 0, [Para(s["note"], 14, False, WARN_INK)], name="Note")
            note_h = min(text_height(note.paras, note.w) + 0.36, 2.2)
        if s["text"]:
            avail = bottom - y - note_h - 0.3 - 1.4  # leave room for the parts list
            t = Text(x, y, w, max(0.6, min(text_height([Para(s["text"], 18)], w), avail)), [Para(s["text"], 18)],
                     name="Step text", min_pt=14)
            sl.items.append(t)
            fit(t)
            y += t.h + 0.3
        sl.items.append(Text(x, y, w, 0.3, [Para("In this step", 12, True, MUTED)], name="Label"))
        y += 0.4
        entries = list(_counts(s, parts).items())
        tools = Para("Tools: " + ", ".join(s["tools"]), 14, False, MUTED) if s["tools"] else None
        tools_h = min(text_height([Para(tools.text, 12)], w), 1.0) + 0.1 if tools else 0
        limit = bottom - note_h - tools_h - (0.1 if tools else 0)
        row, sz, pt = 0.72, 0.62, 14
        if y + len(entries) * row > limit:          # many kinds of part: compact rows
            row, sz, pt = 0.5, 0.42, 12
        room = max(1, int((limit - y) // row))
        shown = entries if len(entries) <= room else entries[:room - 1]
        for key, (count, pid) in shown:
            fam = fam_of.get(pid)
            sl.items.append(Box(x, y, sz, sz, fill=CARD, radius=0.08, name="Part thumb"))
            if fam:
                sl.items.append(Pic(thumb(fam), x + 0.05, y + 0.05, sz - 0.1, sz - 0.1, alt=fam["name"]))
            name = fam["name"] if fam else key
            sl.items.append(Text(x + sz + 0.16, y, w - sz - 0.16, sz, [Para((f"{count}× " if count > 1 else "") + name, pt, True)],
                                 valign="middle", name="Part", min_pt=10))
            y += row
        if len(shown) < len(entries):
            rest = entries[len(shown):]
            names = [fam_of[p]["name"] if p in fam_of else k for k, (_, p) in rest]
            h = max(sz, limit - y)
            head = f"+ {sum(c for _, (c, _) in rest)} more: "
            more = Para(head + ", ".join(names), 10, False, MUTED)
            while len(names) > 1 and text_height([more], w) > h:  # name as many as fit, then "…"
                names.pop()
                more = Para(head + ", ".join(names) + ", …", 10, False, MUTED)
            sl.items.append(Text(x, y, w, h, [more], valign="middle", name="More parts", min_pt=9))
            y += h
        if tools:
            sl.items.append(Text(x, y + 0.05, w, tools_h, [tools], name="Tools", min_pt=11))
        if s["note"]:
            sl.items.append(Box(x, bottom - note_h, w, note_h, fill=WARN_BG, radius=0.1, name="Note box"))
            note.y, note.h = bottom - note_h + 0.18, note_h - 0.36
            sl.items.append(note)
        _footer(sl.items, f"{title} · step {n} of {len(steps)}")
        sl.notes = " ".join(t for t in (s["text"], ("Note: " + s["note"]) if s["note"] else "") if t)
        slides.append(sl)

    if resolved.get("usage"):
        slides.append(usage_slide(project, resolved["usage"], title))
    slides.append(done_slide(project, resolved, parts))

    # Fit every text box, then write both versions.
    warnings = [w for sl in slides for it in sl.items if isinstance(it, Text) for w in [fit(it)] if w]
    images = [to_png(sl, out_dir / f"slide_{i:02d}.png") for i, sl in enumerate(slides, 1)]
    images[0].save(project.build / "slides.pdf", save_all=True, append_images=images[1:], resolution=PX)
    to_pptx(slides, project.build / "slides.pptx", f"{title}: assembly instructions", out_dir)
    for w in warnings:
        print(f"  warning: {w}")
    print(f"Wrote slides.pptx and slides.pdf ({len(slides)} slides)")
    return project.build / "slides.pptx"
