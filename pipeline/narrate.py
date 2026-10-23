"""Record the narration with Piper (offline neural text-to-speech). Runs in its own process:

    python pipeline/narrate.py <project>              the assembly presentation
    python pipeline/narrate.py <project> --operation  the operation slideshow (operation.py)

Writes build/narration/<hash>.mp3 (one clip per line of narration.py's script) and
build/narration.json ({"voice", "items": {key: {"file", "dur"}}}); with --operation,
build/operation_narration/ and build/operation_narration.json from build/operation.json.
Clips are cached by their text, so a rebuild only records lines that changed. The voice model
lives in voices/ (not in git).
"""
import hashlib
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ROOT, Project, read_json, write_json  # noqa: E402
from narration import flat, script  # noqa: E402

VOICE = ROOT / "voices" / "en_GB-cori-high.onnx"
VOICE_NAME = "Cori (Piper, British English)"
LENGTH_SCALE = 1.08          # >1 = a little slower than the model's default; clearer for instructions
BITRATE = 48000              # MP3, mono, 22 kHz: ~6 KB per second of speech


def main():
    project = Project(sys.argv[1]).require()
    if not VOICE.exists():
        raise SystemExit(f"No voice model at {VOICE.relative_to(ROOT)}. See CLAUDE.md (Narration) to download it.")
    if "--operation" in sys.argv[2:]:
        items = read_json(project.build / "operation.json")["narration"]
        record_all(items, project.build / "operation_narration", project.build / "operation_narration.json")
        return
    resolved = read_json(project.resolved_json)
    parts = read_json(project.parts_json)["parts"]
    families = sorted(read_json(project.parts_dir / "index.json"), key=lambda f: (f["kind"] == "fastener", f["name"]))
    items = flat(script(resolved, len(parts), families))
    record_all(items, project.build / "narration", project.build / "narration.json")


def record_all(items, out, manifest_file):
    """Record every item ({"key", "say"}) into `out`, reusing cached clips; writes the manifest."""
    out.mkdir(parents=True, exist_ok=True)
    cache_file = out / "cache.json"
    cache = read_json(cache_file) if cache_file.exists() else {}
    voice = None
    manifest, made = {}, 0
    for it in items:
        h = hashlib.sha1(f"{VOICE.name}|{LENGTH_SCALE}|{it['say']}".encode()).hexdigest()[:16]
        mp3 = out / f"{h}.mp3"
        if not (mp3.exists() and h in cache):
            if voice is None:
                from piper import PiperVoice, SynthesisConfig

                voice = PiperVoice.load(str(VOICE))
                cfg = SynthesisConfig(length_scale=LENGTH_SCALE)
            cache[h] = record(voice, cfg, it["say"], mp3)
            made += 1
        manifest[it["key"]] = {"file": f"{out.name}/{mp3.name}", "dur": cache[h], "say": it["say"]}
    used = {Path(v["file"]).stem for v in manifest.values()}
    for f in out.glob("*.mp3"):
        if f.stem not in used:
            f.unlink()
    write_json(cache_file, {h: d for h, d in cache.items() if h in used})
    write_json(manifest_file, {"voice": VOICE_NAME, "items": manifest})
    total = sum(v["dur"] for v in manifest.values())
    print(f"Narration: {len(manifest)} lines, {total / 60:.1f} min ({made} recorded, {len(manifest) - made} cached)")


def record(voice, cfg, text, mp3):
    """Synthesise `text` to an MP3; returns its duration in seconds."""
    import bpy  # noqa: F401  (Blender's audio library, aud, comes with bpy)
    import aud

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "line.wav"
        with wave.open(str(wav), "wb") as w:
            voice.synthesize_wav(text, w, syn_config=cfg)
        with wave.open(str(wav), "rb") as w:
            rate, dur = w.getframerate(), w.getnframes() / w.getframerate()
        snd = aud.Sound(str(wav))
        snd.write(str(mp3), container=aud.CONTAINER_MP3, codec=aud.CODEC_MP3, rate=rate,
                  channels=aud.CHANNELS_MONO, bitrate=BITRATE)
        del snd  # release the file before the temp folder is removed (Windows)
    return round(dur, 3)


if __name__ == "__main__":
    main()
