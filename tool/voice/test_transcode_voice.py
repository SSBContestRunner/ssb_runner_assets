"""Tests for tool/voice/transcode_voice.py on temporary WAV samples."""

from __future__ import annotations

import math
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import transcode_voice as tv  # noqa: E402


def write_tone(path: Path, *, seconds: float = 0.5, rate: int = 24_000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(rate * seconds)
    samples = [
        int(12_000 * math.sin(2 * math.pi * 440 * index / rate))
        for index in range(frames)
    ]
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", value) for value in samples))


@unittest.skipIf(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    "ffmpeg and ffprobe are required",
)
class TranscodeVoiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="voice_transcode_test_")
        self.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)
        self.source = self.root / "voice"
        self.wav = self.source / "Test" / "Common" / "001.wav"
        self.mp3 = self.wav.with_suffix(".mp3")
        write_tone(self.wav)

    def _run(self, *args: str) -> None:
        argv = ["transcode_voice.py", *args]
        with (
            mock.patch.object(tv, "SOURCE", self.source),
            mock.patch.object(tv, "DESTINATION", self.source),
            mock.patch.object(sys, "argv", argv),
        ):
            tv.main()

    def test_transcodes_to_mono_32k_cbr_40k_and_keeps_wav_by_default(
        self,
    ) -> None:
        self._run("--accent", "Test")

        self.assertTrue(self.mp3.exists())
        self.assertTrue(self.wav.exists(), "default run must keep source WAV")
        encoded = tv.probe(self.mp3)
        self.assertEqual(encoded["codec_name"], "mp3")
        self.assertEqual(int(encoded["channels"]), 1)
        self.assertEqual(int(encoded["sample_rate"]), 32_000)
        self.assertEqual(int(encoded["bit_rate"]), 40_000)
        source_duration = float(tv.probe(self.wav)["duration"])
        self.assertLessEqual(
            abs(source_duration - float(encoded["duration"])), 0.06
        )

    def test_remove_wav_deletes_source_only_with_explicit_flag(self) -> None:
        self._run("--accent", "Test", "--remove-wav")

        self.assertTrue(self.mp3.exists())
        self.assertFalse(self.wav.exists())
        self.assertEqual(int(tv.probe(self.mp3)["bit_rate"]), 40_000)

    def test_validation_rejects_non_mp3_output(self) -> None:
        bad = self.root / "bad.wav"
        write_tone(bad, seconds=0.5, rate=24_000)
        with self.assertRaises(RuntimeError):
            tv.validate(self.wav, bad)


if __name__ == "__main__":
    unittest.main()
