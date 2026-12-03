# Progress

## Status

**0.3.0** was the experiment 41 image: 0.2.0 (the take chain on pads 1–4 with
an EFX + PAN on/off switch, a `HISTORY.TXT` in every take folder, the stereo
AUX send with the AUX 1 + AUX 2 switch, the pad folders' `MASTER.WAV`
anchors written by the firmware, on Zoom's v1.10) with the two AUX output
limiters linked in stereo. It was installed and measured at the AUX jacks on
17 October 2026, with 0.2.0 as the control. 0.2.0 (experiment 40) was
installed with the browser patcher (which makes the image from Zoom's file
and can send it to the mixer) and passed the same day; 0.1.0 (experiment 38)
passed on 16 October. The features have run daily on one mixer since
12 October.
**0.3.1** ([experiment 43](../experiments/43-release/README.md)) is 0.3.0
with one fix. On 0.3.0 and earlier the two-button holds stop responding
after 24.9 days of continuous power, until the mixer is restarted. 0.3.1 was
installed on 15 November 2026, and the holds and a take passed after
start-up. The fix itself has been checked in emulation only. The check on a
mixer needs 25 days of continuous power. Installing 0.4.0 restarted the
mixer, so that check is now on 0.4.0
([future work](future-work.md#release-follow-ups)).

**0.4.0** ([experiment 44](../experiments/44-release/README.md)) is 0.3.1
made from Zoom's v1.20. Zoom replaced v1.10 with v1.20 in late November 2026
and removed the v1.10 download, so 0.3.1 could no longer be made by anyone
without that file. 0.4.0 was installed on 3 December 2026, and its
switches, takes, overdubs, history, anchors, stereo send, File Transfer
Mode, Zoom's quick card test and MIDI clock during a take passed. It needs
ZOOM L6 Editor 2.1.0, as Zoom's v1.20 does.

Recovery from an image that hangs at startup was shown on 16 October 2026
([experiment 18](../experiments/18-recovery-hang/README.md)): the bootloader
runs the PLAY/STOP update before the firmware starts.

Open work: [future work](future-work.md). The detailed log up to 0.1.0 is in
[archive/progress-log.md](archive/progress-log.md).

## How it got here (October 2026)

1. **Can the firmware be changed safely? (1–4, 4–6 Oct)** A changed USB name,
   an executable-code marker, an added routine and a diagnostic probe were
   installed, and stock was restored after each.
2. **Hardware diagnostics (5–18, to 11 Oct)**: file-call and SD timing,
   memory and RAM layout, a startup loader and the source-reuse layout the
   release still uses. Stock was no longer restored between these.
3. **Pre-compressor capture (19–23, 11 Oct)**: a clean copy of each take
   written in real time and handed to a pad. The overdub loop worked, but the
   first take after boot overran its buffer.
4. **Master reference (24–29, 12–14 Oct)**: the pads play the stock
   `MASTER.WAV` in place instead, which needs no capture at all; then the
   four-pad chain, the 2-second minimum and `HISTORY.TXT`.
5. **Stereo AUX (30–33, 15 Oct)**: the stereo send, its mono/stereo switch and
   the everyday build. **34** carries the release review fixes, **35** adds
   the chain on/off switch, **36** hardens the switch holds, **37** diagnoses
   the PAN + LEVEL hold and **38**, 0.1.0, moves the chain to EFX + PAN.
6. **Anchors and limiters (39–41, 16–17 Oct)**: **39** backs up the flash
   and has the firmware write the pad anchors, **40**, 0.2.0, ships that
   with the browser patcher, and **41**, 0.3.0, links the two AUX output
   limiters in stereo.

## Experiments

"Installed" means the image ran on the mixer; each README has the results.

| # | Experiment | Outcome |
|---|---|---|
| 01 | [USB name: stored data](../experiments/01-usb-name/README.md) | Installed; stock restored |
| 02 | [USB name: code marker](../experiments/02-code-marker/README.md) | Installed; stock restored |
| 03 | [Added-code detour](../experiments/03-added-code/README.md) | Installed; stock restored |
| 04 | [Memory and SD timing probe](../experiments/04-health-probe/README.md) | Installed; stock restored |
| 05 | [File-call timing](../experiments/05-timing-probe/README.md) | Installed |
| 06 | [Recorder memory reservation](../experiments/06-memory-reservation/README.md) | Installed |
| 07 | [Storage service](../experiments/07-storage-service/README.md) | Installed; storage redesign needed |
| 08 | [Ring layout](../experiments/08-ring-layout/README.md) | Installed |
| 09 | [SD completion](../experiments/09-sd-completion/README.md) | Installed |
| 10 | [Raw SD interrupts](../experiments/10-sd-raw/README.md) | Installed |
| 11 | [SD commands](../experiments/11-sd-command/README.md) | Installed |
| 12 | [RAM configuration](../experiments/12-memory-capacity/README.md) | Installed |
| 13 | [RAM activity](../experiments/13-ram-activity/README.md) | Installed |
| 14 | [SD startup](../experiments/14-sd-startup/README.md) | Installed |
| 15 | [Startup loader](../experiments/15-loader/README.md) | Installed |
| 16 | [Source reuse](../experiments/16-source-reuse/README.md) | Installed; the release layout |
| 17 | [Dormant boot](../experiments/17-dormant-boot/README.md) | Superseded, not installed |
| 18 | [Early-hang recovery](../experiments/18-recovery-hang/README.md) | Passed (16 October, after experiment 39) |
| 19 | [Capture: tap](../experiments/19-simple-tap/README.md) | Installed; passed |
| 20 | [Capture: takes](../experiments/20-simple-take/README.md) | Installed; passed |
| 21 | [Capture: pad handoff](../experiments/21-simple-handoff/README.md) | Installed; first overdub loop on the mixer |
| 22 | [Capture: worker diagnostics](../experiments/22-simple-diag/README.md) | Installed; found the overrun cause |
| 23 | [Capture: larger buffer](../experiments/23-simple-buffer/README.md) | Installed; first take still overran |
| 24 | [Master reference](../experiments/24-master-ref/README.md) | Installed; passed |
| 25 | [Take chain](../experiments/25-take-chain/README.md) | Installed; passed |
| 26 | [Ignore takes under 2 s](../experiments/26-short-takes/README.md) | Installed; passed |
| 27 | [Everyday build of 26](../experiments/27-everyday/README.md) | Superseded by 28, not installed |
| 28 | [Take history](../experiments/28-take-history/README.md) | Installed; passed |
| 29 | [Everyday build of 28](../experiments/29-daily/README.md) | Installed; passed |
| 30 | [Stereo AUX](../experiments/30-stereo-aux/README.md) | Installed; passed on the jacks |
| 31 | [Everyday build of 30](../experiments/31-daily-stereo/README.md) | Superseded by 32, not installed |
| 32 | [AUX mono/stereo switch](../experiments/32-aux-switch/README.md) | Installed; passed |
| 33 | [Everyday build of 32](../experiments/33-daily-switch/README.md) | Installed; superseded by 34 |
| 34 | [Release review build](../experiments/34-release/README.md) | Installed 16 Oct; passed |
| 35 | [Chain on/off switch](../experiments/35-release/README.md) | Installed 16 Oct; passed |
| 36 | [Misread-tolerant holds](../experiments/36-release/README.md) | Installed 16 Oct; PAN + LEVEL still unreliable |
| 37 | [Panel switch diagnostics](../experiments/37-panel-diag/README.md) | Installed 16 Oct; found PAN lost while LEVEL held |
| 38 | [Release 0.1.0: EFX + PAN](../experiments/38-release/README.md) | Installed 16 Oct; passed |
| 39 | [Firmware-written anchors, flash backup](../experiments/39-flash-diag/README.md) | Passed (toward 0.2.0) |
| 40 | [Release 0.2.0](../experiments/40-release/README.md) | Installed 17 October; passed; release 0.2.0 |
| 41 | [Linked AUX limiters](../experiments/41-linked-limiters/README.md) | Installed 17 October; passed on the jacks; release 0.3.0 |
| 42 | [Task stack headroom](../experiments/42-stack-headroom/README.md) | Built 17 October; not installed |
| 43 | [Release 0.3.1: holds after weeks of power](../experiments/43-release/README.md) | Installed 15 November; holds and a take passed; this is 0.3.1 |
| 44 | [Release 0.4.0: made from Zoom's v1.20](../experiments/44-release/README.md) | Installed 3 December; passed; this is 0.4.0 |

## Checks

`tools/firmware/verify_release.py` builds the release and runs its suites from a
fresh clone. `tools/firmware/verify_redesign.py` runs every offline suite in
the repository, research included (see [setup](setup.md)).
