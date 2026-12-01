# Release 0.4.0: made from Zoom's v1.20

[Release 0.3.1](../43-release/README.md) made from Zoom's L6 firmware v1.20
instead of v1.10. The features are the same. Everyday build.

**Built and checked in emulation on 2 December 2026. Not yet installed on a
mixer.** It becomes release 0.4.0 once the checks below pass on the mixer and
its hash is pinned.

Build: `python tools/firmware/build_release.py` (the `release` mode of
`build_master_trial.py`). On 2 December 2026 it gave:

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
  on 2 December 2026; the address map could not, since the codes are not
  addresses.
- The worker treats Zoom's card test like a recording. While the test
  runs, history, anchors and probes wait, because the test measures the
  card's speed through the recorder's own writer.
- Two displaced instructions differ. The stop cursor setter now loads
  `#0xddc8`, the low half of v1.20's settings block, and the mono pan
  veneer's branch has a different target.
- The added code goes into the same place in v1.20's DSP source span: code
  at 0x800aae88, globals at 0x800b2200, 9,077 bytes to spare.
- The current sources built for v1.10 give the 0.3.1 image byte for byte
  (`build_master_trial.py tree_0_3_1`). The port therefore changed only stock
  addresses and layout.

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
  `verify_patcher.py` (3 groups).
- Against v1.10, with the v1.10 file present: every earlier installed image
  rebuilds byte for byte, and the current sources give 0.3.1.

Nothing has run on a mixer.

## On the mixer

Install with `python tools/device/install_release.py --any-image --eject`
(0.4.0 has no published hash yet), then update with PLAY/STOP + POWER. Note
the date and what each step showed.

1. **Start-up.** The mixer starts and works as a mixer. ZOOM L6 Editor shows
   the system version.
2. **Both holds.** EFX + PAN, then AUX 1 + AUX 2, each held for 1.5 s, twice.
   Each shows its blink or steady pattern for 2 seconds.
3. **A take onto pad 1.** With the chain on, record a take of at least
   10 s. A few seconds after stopping, pad 1 plays it, and its folder has a
   `HISTORY.TXT` with no entries.
4. **Overdub.** Record a second take while pad 1 plays. Afterwards pad 1
   plays the new take, pad 2 the first, and the new take's `HISTORY.TXT`
   names the first.
5. **Anchors and restart.** `SOUND_PAD/PAD1`–`PAD4` each hold the 0.1 s
   `MASTER.WAV`. Switch off and on; pads 1 and 2 still play the two takes.
6. **Stereo send.** Switch to stereo and pan a channel hard left, then hard
   right. It is heard on AUX 1, then on AUX 2. Optionally repeat
   experiment 41's limiter run with `tools/device/l6_aux_limiter_test.py`.
7. **File Transfer Mode.** Enter and leave it from ZOOM L6 Editor. A pad
   folder's `MASTER.WAV` deleted while in it comes back a few seconds after
   leaving.
8. **Zoom's card test.** Run the quick test from ZOOM L6 Editor with the
   chain on, then record a take. The test should give the same result as on
   Zoom's own v1.20 firmware, and the take should join the chain. Afterwards
   check that no stray `MASTER.TMP` or `HISTORY.TMP` is left on the card and
   that `A:\Work` is gone.
9. **MIDI clock during a take.** Start recording, then start MIDI clock into
   the L6 from a DAW or sequencer, stop it, and stop recording. The take
   still joins the chain and gets its `HISTORY.TXT`.
10. **INPUT 5/6.** Start the mixer with a cable in INPUT 6 R only. INPUT 5 can
   still be used in mono (Zoom's v1.20 fix).

Optionally, install `trial_0_4_0` first and read the status twice at idle and
once after a take with `tools/device/l6_padref_probe.py`.

When these pass, add the image hash to `MODES['release']` in
`build_master_trial.py` and run `build_release.py`. That writes
`patcher/recipes/0.4.0.json` and makes 0.4.0 current for v1.20 in
`patcher/recipes/index.json`. Publish the patcher only after that, because its
page already asks for the v1.20 zip.
