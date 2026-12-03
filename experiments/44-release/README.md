# Release 0.4.0: made from Zoom's v1.20

Release 0.4.0 is [release 0.3.1](../43-release/README.md) made from Zoom's
L6 firmware v1.20 instead of v1.10, with the same features. Like 0.3.1 it is
an everyday build, without the diagnostics.

**Installed 3 December 2026; the checks on the mixer passed. This is
release 0.4.0.**

Build: `python tools/firmware/build_release.py` (the `release` mode of
`build_master_trial.py`, pinned to the `v0.4.0` tag):

```text
dc1d9d9fb7d3e01467326e9fe18f70d84fe0f3d03f721dc198159f29d606e763  L6.BIN
```

The diagnostic build `build_master_trial.py trial_0_4_0` adds the status
query (schema 5), for reading the worker's state over MIDI with
`tools/device/l6_padref_probe.py`.

## Why

Zoom put v1.20 on its L6 support page in late November 2026 and removed
v1.10, whose download link now returns 404. The patcher and the build start
from Zoom's file, so nobody who lacked the v1.10 zip could make 0.3.1 any
more.

## What v1.20 changes

Zoom's version history lists a write-speed test for the microSD card, started
from ZOOM L6 Editor, and a fix for INPUT 5 starting in stereo when a cable
was in INPUT 6 R at power-on. Comparing the two images
([findings](../../docs/research/firmware_v120_findings.txt)) shows more:

- The main program is 6,152 bytes longer, so almost every function moved,
  by up to 0x16c0 bytes.
- The RAM data starts 0x113000 lower, directly after the image.
- The recorder's ring holds 6 s per lane (288,000 frames) instead of 5 s.
- A new state byte (0x800e2f0c) marks a card test in progress. While it is
  set, the record and play requests from the panel are refused, and so are
  some of RecPlayCtl's callbacks.
- RecPlayCtl has one more request than in v1.10.
- The DSP code is the same apart from moved addresses; the two limiter call
  sites moved by 8 bytes.
- The panel firmware is identical, and the update carries no bootloader.

## The port

- Each stock address the release uses is written with both values,
  `AT(v1.10, v1.20)` (`src/capture/master/stock_target.h`), and the build
  picks one with `-DL6_STOCK`. The Python tools and the emulation rigs
  translate their v1.10 addresses through a reviewed map
  (`tools/firmware/stock_target.py`, `stock_v120_map.json`).
- Main's category 2 event codes from 0x37 up moved by 2. The delayed USB
  stop and start that File Transfer Mode arms are 0xa4/0xa5 in v1.20, and
  its 0xa2/0xa3 mean MIDI clock detected and lost. The release counts the
  USB pair as storage changes, so its test uses both versions' codes
  (`USB_STOP_EVENT`, `USB_START_EVENT` in `stock.h`). A review found this
  on 2 December 2026. The address map could not have found it, because the
  codes are not addresses.
- The worker treats Zoom's card test like a recording. While the test
  runs, history, anchors and probes wait, because the test measures the
  card's speed through the recorder's own writer.
- Two displaced instructions differ. The stop cursor setter now loads
  `#0xddc8`, the low half of v1.20's settings block, and the mono pan
  veneer's branch has a different target.
- The added code goes into the same place in v1.20's DSP source span: code
  at 0x800aae88, globals at 0x800b2200, 9,077 bytes to spare.
- The current sources built for v1.10 give the 0.3.1 image byte for byte
  (`build_master_trial.py tree_0_3_1`), so the port changed nothing in the
  v1.10 build. Built for v1.20, the code also differs in the event codes and
  the card test wait above.

## Checks (2 December 2026)

All in emulation, against Zoom's v1.20 image:

- `verify_master_everyday.py` (3 groups): the image has the fifteen sites
  and the two limiter call sites; the original reset and scatter loader
  expand it; the patcher recipe rebuilds it.
- `verify_master_ref.py everyday` (28 groups): take chain, history, anchors
  and the chain switch, with v1.20's own recorder, catalogue, reload,
  assignment, settings save and start-up code. Main's storage packets use
  v1.20's codes, MIDI clock packets change nothing, and the worker waits
  while the card test runs.
- `verify_bootloader.py` (4 groups, needs the private flash backup): the
  mixer's own bootloader, executed in emulation, accepts the 0.4.0 image and
  rejects a damaged copy, and after a hanging image or a power cut during
  an update, PLAY/STOP and Zoom's v1.20 restore the mixer.
- `verify_stereo_aux_hooks.py everyday` (6 groups), `verify_long_uptime.py`
  (7 groups), `verify_aux_limiter.py` (6 groups, v1.20's DSP code) and
  `verify_patcher.py` (4 groups).
- Against v1.10, with the v1.10 file present, the everyday and release images of experiments 26 to 36, 38, 40, 41 and 43
  rebuild byte for byte from their commits or tags, and the current sources
  give 0.3.1. The diagnostic images of experiments 24, 25, 37 and 39 are not
  rebuilt.

## Results (3 December 2026)

Installed over 0.3.1 with `install_release.py --any-image --eject` through
File Transfer Mode (`l6_transfer_mode.py`), then the PLAY/STOP update. The
card's previous `L6.BIN` was the 0.3.1 image. Each step below passed.
Zoom's INPUT 5/6 fix was not checked, because no cable was at hand; the
release does not touch that code.

1. **Start-up.** The mixer started and worked as a mixer. ZOOM L6 Editor
   2.1.0 showed Device Version 1.20. Editor 2.0.0 refused to connect ("App
   version is too old"), so v1.20, and 0.4.0 with it, needs Editor 2.1.0.
2. **Both holds.** EFX + PAN and AUX 1 + AUX 2 each gave both patterns.
3. **A take onto pad 1.** Pad 1 played the take a few seconds after it
   stopped. Its `HISTORY.TXT` read `END 0`.
4. **Overdub.** A second take with pad 1 playing: afterwards pad 1 played it
   and pad 2 the first. Its `HISTORY.TXT` named the first take.
5. **Anchors and restart.** `SOUND_PAD/PAD1`–`PAD4` each held the
   38,912-byte `MASTER.WAV`. After switching off and on, pads 1 and 2 still
   played the two takes.
6. **Stereo send.** A channel panned hard left was heard on AUX 1 and panned
   hard right on AUX 2. The limiter run of experiment 41 was not repeated.
7. **File Transfer Mode.** `PAD3`'s `MASTER.WAV` was removed while the card
   was mounted. Within 15 s of leaving the mode it was back, byte for byte.
   This is the path the event-code fix above concerns. The mode was entered
   and left with `l6_transfer_mode.py`, which sends the Editor's messages,
   not with the Editor's button.
8. **Zoom's card test.** SD Card Quick Test in Editor 2.1.0 gave "Result:
   Pass". A take recorded after it joined the chain. Afterwards the card had
   no `A:\Work` folder and no `.TMP` file. The full test was not run, and the
   quick test was not run on Zoom's own v1.20 for comparison.
9. **MIDI clock during a take.** During a 24 s take, `l6_midi_clock.py`
   sent MIDI Start, 8 s of clock and Stop to the L6's USB MIDI I/O port.
   The take joined the chain and got its `HISTORY.TXT`.

The diagnostic build `trial_0_4_0` was not installed.

## Still to do

The checks still to do on the mixer are in
[future work](../../docs/future-work.md#release-follow-ups).
