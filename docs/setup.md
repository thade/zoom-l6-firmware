# Build from source

Everything here runs offline on your computer; nothing talks to the mixer
until you install (see the [README](../README.md#install)). On Windows, or
without Python, use the [browser patcher](https://thade.github.io/zoom-l6-firmware/)
instead.

## 1. Requirements

- macOS or Linux, **git** and **Python 3.12 or newer** (macOS's built-in
  Python 3.9 is too old: rebuilding earlier experiments needs 3.12's archive
  extraction). The compiler comes as a Python package (zig 0.13).
- A **full clone**: `git clone https://github.com/thade/zoom-l6-firmware.git`,
  then `cd zoom-l6-firmware`. A ZIP download or `--depth 1` clone builds the
  release but cannot rebuild the earlier experiments, which build from the
  commits or tags they were made from (0.3.1 also builds without its tag,
  from the current sources). They also
  need Zoom's v1.10 (step 3).

## 2. Python environment

Run commands from the repository root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-research.txt
```

## 3. Zoom's v1.20 firmware

Download **L6 System Version 1.20** from Zoom's
[L6 support page](https://zoomcorp.com/en/us/digital-mixer-multi-track-recorders/digital-mixer-recorder/livetrak-l6-final/l6-support/)
(the LiveTrak **L6**, not the L6max, which has its own firmware). On
2 December 2026 the file was `L6_v1.20_E.zip` (2,958,823 bytes, SHA256
`35991545a07b41266c83c5e75b32764c2e0526e20dd2aecd0ed563e26630b827`), at
https://zoomcorp.com/documents/3581/L6_v1.20_E.zip. Unzip it and copy
`L6_v1.20_E/L6.BIN` to `Reference/L6_v1.20_E/L6.BIN`, then check it:

```sh
shasum -a 256 Reference/L6_v1.20_E/L6.BIN
```

```text
0517813eca54f29f6bb70d2010d9b34642c16613bea3e7c8c9e6d73bf1c5ba60
```

The tools refuse any other file in its place. `Reference/` is ignored by
git: Zoom's firmware is never committed.

Releases up to 0.3.1 were made from v1.10, which Zoom stopped offering in
late November 2026 (its link now returns 404). If you have its `L6.BIN`
(SHA256 `64f1f36b8383176b5d841911fbf3c16205139a313ee88be906f313b1a98a33fb`),
put it at `Reference/L6_v1.10_E/L6.BIN`. In a full clone the release check
then also rebuilds most earlier images, and you can rebuild them yourself
(below). The older experiment tools and research suites were written for
v1.10 and need it too.

## 4. Build and check the release

```sh
python tools/firmware/verify_release.py
```

This builds the emulator fixtures, builds the release, and runs its offline
checks against v1.20 (a few minutes). With the v1.10 file present it also
checks that the images of experiments 26 to 36, 38, 40, 41 and 43 rebuild
and that the current sources built for v1.10 still give the 0.3.1 image. It
prints the release folder and image hash. The image alone:

```sh
python tools/firmware/build_release.py
```

Both write `release/0.4.0/`: `L6.BIN`, `SHA256SUMS`, `manifest.json` and
`recipe.json` (the same release for the browser patcher). The build is
reproducible. It stops if the image differs from its published hash, which
is:

```text
dc1d9d9fb7d3e01467326e9fe18f70d84fe0f3d03f721dc198159f29d606e763  L6.BIN
```

The tools choose the stock version with the environment variable
`L6_STOCK`: `1.10` (the default, for the older experiment tools) or `1.20`.
The release tools set it themselves. To run one release suite by hand after
the release check has built the fixtures once, run it from `tests/emulation`
with the tools on the path and the version set:

```sh
cd tests/emulation
L6_STOCK=1.20 PYTHONPATH=../../tools/firmware:../../tools/device python verify_master_everyday.py
```

Then [install](../README.md#install).

### Numbered USB inputs first

To keep the overdub and stereo AUX features while moving the master pair to
USB 11/12, use the experimental build flag:

```sh
python tools/firmware/build_release.py --usb-inputs-first
```

This writes `release/0.4.0-usb-inputs-first/`, not the default release folder.
Copy that folder's `L6.BIN` to the card yourself and follow the
[update procedure](../README.md#install). The installer script still selects
the default release. This variant is not added to the hosted browser patcher.
See [USB input order](usb-reorder.md) for testing limits and verification.

## Rebuilding earlier experiments

`tools/firmware/build_master_trial.py <mode>` rebuilds any installed
experiment image from 24 on, byte for byte, from the commit it was built from
(modes are listed in its docstring); `deployment/` holds the output and is
ignored by git. Every image up to 0.3.1 needs Zoom's v1.10 (step 3). The experiment READMEs in `experiments/` describe each one.

## Full research regression

```sh
python tools/firmware/verify_redesign.py
```

Runs every offline suite in the repository (about 100, including the
research toward 0.1.0: the overdub prototype, the capture designs and the
hardware probes). Some research suites need local images from earlier
experiments or private recordings that are not included, so this is a
development tool, not part of the release checks. The live device helpers in
`tools/device/` use macOS frameworks (CoreMIDI, `/Volumes`); the emulator
checks need no mixer.

## The REAPER importer

`tools/reaper/import.sh` and `import_take.py` ([README](../README.md#using-it))
need only the Python environment of step 2. Its check builds a card of made-up takes
with known offsets and, when the 2 October 2026 recordings are present
locally, finds the three offsets measured then:

```sh
python tests/tools/verify_import_take.py
```

## Local files

- `Reference/`: Zoom's firmware download and manuals.
- `release/`: built release images and card backups made by the installer.
- `deployment/`: experiment images, manifests and device evidence.
- `analysis/`: generated reports and private recordings.
- `.zig-cache/`, `src/**/*.elf`: build output.

All are ignored by git. Public experiment summaries live in `experiments/`
and written research in `docs/research/`.
