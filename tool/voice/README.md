# Voice clip post-processing and transcoding

`voice/` holds the shipped voice library for the app: `Global`, `US`, `UK`,
`JP`, `IN`, `RU` and `CN`, all stored as 32 kHz mono CBR 40 kbps MP3 files.
Do not re-encode the committed library unless new or replacement material is
being added.

## Requirements

- Python 3.10+
- `ffmpeg` and `ffprobe` on `PATH` (with `libmp3lame`)

Run the tool from the root of this repository (or from the root of an
`assets` submodule checkout, which is the same directory):

```sh
cd ssb_runner_assets
python3 tool/voice/transcode_voice.py
python3 tool/voice/transcode_voice.py --accent CN --force
```

Options:

- `--accent NAME` converts one accent directory (repeatable); omit it to
  convert every accent under `voice/`.
- `--force` rebuilds an existing MP3 even when it is newer than the WAV.
- `--remove-wav` deletes each source WAV only after its encoded MP3 passes
  validation. WAVs are kept by default.

## Material preparation vs. transcoding

Preparing new voice material is a two-step process:

1. **Post-processing (offline, before this repository).** Raw recordings or
   TTS downloads are trimmed, loudness-normalised and checked for clipping
   and duplicates by the material producer, then exported as WAV under the
   target `voice/<Accent>/...` directory. The app never downloads or
   synthesises TTS at build or run time, and no TTS client or credentials are
   kept in either the assets repository or the main app repository.
2. **Transcoding (this tool).** `transcode_voice.py` resamples each WAV to
   mono 32 kHz and encodes CBR 40 kbps MP3 with the Xing/LAME header so the
   decoded duration stays within 60 ms of the WAV. It validates codec, mono,
   sample rate, bitrate and duration; an invalid result fails the run.

## Tests

The transcoder unit test uses temporary directories and temporary WAV samples
only; it never writes into `voice/`:

```sh
python3 tool/voice/test_transcode_voice.py
```

The test is skipped when `ffmpeg` or `ffprobe` is unavailable.
