#!/usr/bin/env python3
"""Fetches the temporary CC0 music and ambient bed and converts them for the client (OGG Vorbis q5, stereo, 48 kHz).

Needs ffmpeg. Loudness is set by a measured gain (BS.1770 integrated, ffmpeg ebur128): music -23 LUFS, bed -32 LUFS.
Sources and licences are recorded in src/Singularity.Client.Spike/LICENSES.md; the downloads stay in a temp dir, only the OGG is kept.
Usage: python3 tools/audio/prepare_external.py
"""
import os
import re
import subprocess
import sys
import tempfile

import safe_download

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "Singularity.Client.Spike", "assets", "audio")
BASE = "https://opengameart.org/sites/default/files/"
# sha256 of each downloaded source (code audit C4). None = not pinned yet: the run is refused and prints the observed hash.
# Pinned 2026-11-30 by the Orchestrator from a single https download (trust on first use; the originals are not in the
# repository, only the converted OGG files). A changed upstream file fails the run instead of entering the client.
PINS = {
    "irradiated_skies.ogg": "9bae6fb4282dbe226014273d39aa90295cce0896c21aaf6b4cd7e7474459857c",
    "led_twlight.ogg": "7e89dcdec58d04747ef55f51a3a9e4d8981691ee862c45f57d76509515d99622",
    "light_through_a_pale_window.mp3": "cd34b803c4063db6c9d045f7338dcd3bbb8e551e4e4d2bcafd88470d2dffc87e",
}
# (url file, output path, target LUFS, trim seconds or 0)
ITEMS = [
    ("irradiated_skies.ogg", "music/irradiated_skies.ogg", -23.0, 0),
    ("led_twlight.ogg", "music/led_twilight.ogg", -23.0, 0),
    ("light_through_a_pale_window.mp3", "ambient/pale_window.ogg", -32.0, 120),
]


def measure(path):
    out = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?\d+\.\d+) LUFS", out)[-1])


def check_pin(name, data):
    """Raises HashMismatch unless data matches the pinned sha256 of name; nothing is written before this passes."""
    got = safe_download.sha256_bytes(data)
    want = PINS.get(name)
    if want is None:
        raise safe_download.HashMismatch("%s has no pinned sha256 (observed %s); verify it and set it in PINS" % (name, got))
    if got != want:
        raise safe_download.HashMismatch("%s: sha256 %s differs from the pinned %s" % (name, got, want))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for src, dst, target, trim in ITEMS:
            raw = os.path.join(tmp, os.path.basename(src))
            data = safe_download.fetch_bytes(BASE + src, {"User-Agent": "Mozilla/5.0"})
            check_pin(src, data)
            with open(raw, "wb") as f:
                f.write(data)
            cut = ["-t", str(trim)] if trim else []
            wav = os.path.join(tmp, "x.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, *cut, "-ar", "48000", "-ac", "2", wav], check=True)
            gain = target - measure(wav)
            out = os.path.join(ROOT, dst)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89", "-c:a", "libvorbis", "-q:a", "5", out], check=True)
            print(f"{dst}: gain {gain:+.1f} dB -> {measure(out):.1f} LUFS")


if __name__ == "__main__":
    try:
        main()
    except safe_download.HashMismatch as e:
        sys.exit("ERROR: %s" % e)
