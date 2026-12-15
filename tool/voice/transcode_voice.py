#!/usr/bin/env python3
"""Transcode the WAV voice library to compact MP3 assets in place.

Run this tool from the assets repository root (or from a checkout of the
`assets` submodule, whose root is the assets repository root):

  python3 tool/voice/transcode_voice.py [--accent Global ...] [--force]
                                        [--remove-wav]

The canonical voice assets live under `voice/` in this repository and are
shipped as 32 kHz mono CBR 40 kbps MP3. MPEG-1 Layer III at that profile is
what the pure Dart decoder supports on every platform, while cutting the
library by roughly 8x. The app decodes the MP3 back to 24 kHz PCM, so the
runtime mixing pipeline and its timing constants stay unchanged.

This tool only resamples and encodes prepared WAV clips. Any trim, loudness
normalisation or silence trimming of TTS downloads is offline material
post-processing and happens before the WAVs reach `voice/`; it is not part of
this transcode step and this repository does not bundle a TTS client.

Without `--accent` every accent directory under `voice/` is converted. Each
MP3 is validated for mono audio, a 32 kHz sample rate, CBR 40 kbps and a
duration within 60 ms of its source WAV before it is accepted. Source WAVs are
kept by default; `--remove-wav` deletes a source only after its MP3 validates.
Do not point test renders at the shipped `voice/` tree: use a temporary
directory copy and leave the committed library untouched.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "voice"
DESTINATION = SOURCE
SAMPLE_RATE = 32_000
BITRATE = "40k"
BITRATE_BPS = 40_000
# A 60 ms tolerance covers MP3 frame padding and the LAME gapless header.
DURATION_TOLERANCE = 0.06


def probe(path: Path) -> dict[str, object]:
    output = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=sample_rate,channels,duration,codec_name,bit_rate",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = json.loads(output.stdout).get("streams") or []
    if not streams:
        raise RuntimeError(f"no audio stream in {path}")
    return streams[0]


def transcode(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-codec:a",
            "libmp3lame",
            "-b:a",
            BITRATE,
            # The LAME/Xing header carries the encoder delay/padding, which is
            # what keeps decoded clip lengths equal to the WAV source.
            "-write_xing",
            "1",
            str(destination),
        ],
        check=True,
    )


def validate(source: Path, destination: Path) -> None:
    original = probe(source)
    encoded = probe(destination)
    if encoded.get("codec_name") != "mp3":
        raise RuntimeError(f"{destination}: expected mp3, got {encoded}")
    if int(encoded.get("channels", 0)) != 1:
        raise RuntimeError(f"{destination}: expected mono, got {encoded}")
    if int(encoded.get("sample_rate", 0)) != SAMPLE_RATE:
        raise RuntimeError(f"{destination}: expected {SAMPLE_RATE} Hz, got {encoded}")
    bit_rate = encoded.get("bit_rate")
    if bit_rate is not None and int(bit_rate) != BITRATE_BPS:
        raise RuntimeError(
            f"{destination}: expected CBR {BITRATE_BPS} bps, got {bit_rate}"
        )
    source_duration = float(original.get("duration", 0))
    encoded_duration = float(encoded.get("duration", 0))
    if abs(source_duration - encoded_duration) > DURATION_TOLERANCE:
        raise RuntimeError(
            f"{destination}: duration {encoded_duration:.3f}s does not match "
            f"source {source_duration:.3f}s"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--accent",
        action="append",
        choices=sorted(p.name for p in SOURCE.iterdir() if p.is_dir()),
        help="accent directory to convert (repeatable); default is all",
    )
    parser.add_argument("--force", action="store_true", help="rebuild existing files")
    parser.add_argument(
        "--remove-wav",
        action="store_true",
        help="delete each WAV after its MP3 validates",
    )
    args = parser.parse_args()

    accents = args.accent or sorted(p.name for p in SOURCE.iterdir() if p.is_dir())
    if not accents:
        raise SystemExit(f"no accents under {SOURCE}")

    total_source = 0
    total_encoded = 0
    converted = 0
    for accent in accents:
        for source in sorted((SOURCE / accent).rglob("*.wav")):
            relative = source.relative_to(SOURCE).with_suffix(".mp3")
            destination = DESTINATION / relative
            total_source += source.stat().st_size
            if (
                destination.exists()
                and not args.force
                and destination.stat().st_mtime >= source.stat().st_mtime
            ):
                total_encoded += destination.stat().st_size
                if args.remove_wav:
                    validate(source, destination)
                    source.unlink()
                continue
            transcode(source, destination)
            validate(source, destination)
            total_encoded += destination.stat().st_size
            converted += 1
            if args.remove_wav:
                source.unlink()

    print(
        f"converted {converted} clip(s); "
        f"{total_source / 1024 / 1024:.2f} MiB -> "
        f"{total_encoded / 1024 / 1024:.2f} MiB"
    )
    if shutil.which("du") is not None:
        subprocess.run(["du", "-sh", str(DESTINATION)], check=False)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f"command failed: {error}")
