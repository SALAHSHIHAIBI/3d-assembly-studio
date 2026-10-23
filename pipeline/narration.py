"""What the narration says, slide by slide. One source for the recorded voice (narrate.py), the
narrated presentation (presentation.py) and the narrated video (render.py).

Each item: {"key": unique id, "say": text as spoken, "show": text as displayed (for word
highlighting; None when the item isn't shown word by word), "role": title|text|note|tools|part|usage}.
"""
import re

WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()


def count_word(n):
    return WORDS[n] if n < len(WORDS) else str(n)


def plural(name, n):
    if n == 1:
        return name
    # "Planet Gear" -> "Planet Gears"; part numbers like "F625ZZ" can't be pluralised, so say "times three"
    return f"{name}s" if name[-1:].islower() else f"{name}, times {count_word(n)}"


def speech(text):
    """Text as it should be said: "M5x30" -> "M5 by 30", "3×" -> "3 times"."""
    t = re.sub(r"(\d)\s*[x×]\s*(\d)", r"\1 by \2", text or "")
    return re.sub(r"(\d)×", r"\1 times", t)


def sentences(text):
    return [s.strip() for s in re.findall(r"[^.!?]+[.!?]*[\"')]*\s*", text or "") if s.strip()]


BIG_BOM = 16   # more part kinds than this: summarise the parts list instead of reading every line


def parts_lines(families, item):
    if len(families) <= BIG_BOM:
        return [item("parts", "Check you have every part.")] + [
            item(f"part{i}", f"{count_word(f['count']).capitalize()} {plural(f['name'], f['count'])}.", role="part")
            for i, f in enumerate(families)]
    main = [f for f in families if f["kind"] != "fastener"]
    fast = [f for f in families if f["kind"] == "fastener"]
    n_main, n_fast = sum(f["count"] for f in main), sum(f["count"] for f in fast)
    text = f"Check you have every part: {n_main} parts of {len(main)} kinds"
    text += f", plus {n_fast} screws, nuts and other fasteners of {len(fast)} kinds." if fast else "."
    return [item("parts", text + " They're all listed here, with pictures. Tick them off before you start.")]


def script(resolved, n_parts, families):
    """{"title": [...], "overview": [...], "parts": [...], "steps": {index: [...]}, "usage": [...], "done": [...]}"""
    title, steps = resolved["title"], resolved["steps"]
    tools = sorted({t for s in steps for t in s["tools"]})

    def item(key, say, show=None, role="title"):
        return {"key": key, "say": speech(say), "show": show, "role": role}

    out = {
        "title": [item("title", f"Assembly instructions for the {title}. {count_word(len(steps)).capitalize()} steps, "
                                f"{n_parts} parts.")],
        "overview": [item("overview", f"Here's what you're building. Lay out all {n_parts} parts before you start. "
                                      + (f"You'll need: {', '.join(tools)}." if tools else "No special tools are needed."))],
        "parts": parts_lines(families, item),
        "steps": {},
        "done": [item("done", f"Assembly complete. All {n_parts} parts of the {title} are in place.")],
    }
    for s in steps:
        n = s["index"]
        items = [item(f"s{n}.title", f"Step {n}. {s['title']}.")]
        items += [item(f"s{n}.text{i}", t, t, "text") for i, t in enumerate(sentences(s["text"]))]
        items += [item(f"s{n}.note{i}", ("Note: " if i == 0 else "") + t, t, "note") for i, t in enumerate(sentences(s["note"]))]
        if s["tools"]:
            items.append(item(f"s{n}.tools", f"You'll need: {', '.join(s['tools'])}.", role="tools"))
        out["steps"][n] = items
    usage = resolved.get("usage")
    out["usage"] = []
    if usage:   # the "How to use it" slide: its title, each numbered instruction, then the note
        out["usage"] = [item("usage.title", f"{usage['title']}.")]
        out["usage"] += [item(f"usage{i}", t, t, "usage") for i, t in enumerate(usage["steps"])]
        out["usage"] += [item(f"usage.note{i}", ("Note: " if i == 0 else "") + t, t, "note")
                         for i, t in enumerate(sentences(usage["note"]))]
    return out


def flat(sc):
    return [*sc["title"], *sc["overview"], *sc["parts"], *(i for v in sc["steps"].values() for i in v),
            *sc.get("usage", []), *sc["done"]]


def up_to_date(items, manifest):
    """True if every item has a recording of exactly its current text."""
    return all(i["key"] in manifest and manifest[i["key"]].get("say") == i["say"] for i in items)
