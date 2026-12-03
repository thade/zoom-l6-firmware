# Future work

Open work after 0.4.0. Items are ideas or agreed requirements, not
implemented features; check one off only with a linked implementation or
hardware result. An emulator result does not complete a hardware item.

## Release follow-ups

- [ ] Leave the mixer on for 25 days with 0.4.0 to check the hold fix of
      0.3.1 on a mixer. 0.4.0 was installed just after midnight on
      3 December 2026, so this is due from 28 December 2026 if the power
      stays on ([experiment 43](../experiments/43-release/README.md)).
- [ ] Run Zoom's full SD card test with 0.4.0 installed. The quick test
      passed on 3 December 2026
      ([experiment 44](../experiments/44-release/README.md)).
- [ ] Repeat experiment 41's limiter measurement at the AUX jacks on 0.4.0.
- [ ] Check Zoom's INPUT 5/6 fix with 0.4.0 installed.
- [ ] Test on the mixer: scene saves and recalls in stereo, MIDI and Editor
      send changes in stereo, a mono channel's pan in stereo, and the AUX
      switch in the setting and test modes (all covered in emulation only).
- [ ] Power loss right after stopping a take, while its history is written.
- [ ] Rapid back-to-back takes: queue a second stopped take instead of
      dropping one when the history of the first is still being written.
- [ ] Run [experiment 42](../experiments/42-stack-headroom/README.md) on
      the mixer: the stack headroom of the stock recorder, Main and MIDI
      tasks with the hooks running. From the code the hooks add at most
      about 400 bytes to the recorder's 16 KiB and 220 to Main's 32 KiB; the
      trial builds' status query, about 630 bytes on a 4 KiB MIDI task, is
      the one to watch ([task stack findings](research/task_stack_findings.txt)).
- [ ] While the firmware writes a pad folder's `MASTER.WAV` (about a dozen
      file calls in one worker step), the switch-hold detector does not poll,
      so on a slow card a hold in progress may restart. Only when an anchor
      is created; could write one chunk per step
      ([experiment 40](../experiments/40-release/README.md)).
- [x] The PAN + LEVEL hold was unreliable on the mixer. Experiment 36 made
      the holds tolerate a misread poll; the diagnostic build (experiment 37)
      then showed the panel often never reports PAN while LEVEL is held (they
      are in different key groups), so experiment 38 uses EFX + PAN, in the
      same group as the reliable AUX 1 + AUX 2.
- [x] Small code tidy-ups for the next image: the switch arming compares
      signed; inherited version 1 history lines are taken newest first; one
      shared header for stock addresses (`stock.h`) and `panel_recording`
      next to `recorder_busy` (0.2.0, [experiment 40](../experiments/40-release/README.md)).
- [x] 0.2.0: recovery from an image that hangs before start-up completes:
      the bootloader read and emulated from a full flash backup
      ([experiment 39](../experiments/39-flash-diag/README.md),
      [bootloader findings](research/bootloader_findings.txt)), then
      [experiment 18](../experiments/18-recovery-hang/README.md) passed on
      the mixer. The README and the patcher say so.
- [x] 0.2.0: the firmware writes the pad folders' `MASTER.WAV` anchors itself
      (experiment 39), so installing needs only `L6.BIN`
      ([experiment 40](../experiments/40-release/README.md), passed on the
      mixer); the installer, README and setup no longer copy the anchor.

## Browser patcher

Done: the [patcher page](https://thade.github.io/zoom-l6-firmware/) makes
the release from Zoom's file and, in Chrome or Edge, sends it to the mixer
([patcher/](../patcher/README.md), [experiment 40](../experiments/40-release/README.md)).

- [ ] Send to the mixer on Windows (Chrome or Edge): the L6's MIDI port names
      there, and whether the folder picker accepts the card's top folder
      (a drive root). Only Chrome on macOS has been tried.
- [ ] The download route in Safari and Firefox, end to end on a real card.
- [x] 0.3.0: each release keeps the earlier recipes in `patcher/recipes/`
      (`build_release.py` adds the new one to `index.json`), so
      `?version=0.2.0` rebuilds the exact image someone installed.

## Four-pad take history

Done: pads 1–4 hold the four newest takes, newest first, independent of which
take was used as backing ([experiment 25](../experiments/25-take-chain/README.md)).

- [ ] Selecting an older backing, undo, redo and starting a new song: today
      the user picks any pad, and the chain always shows the newest four.

## Normal and overdub modes

Done: hold EFX + PAN to turn the chain on or off, remembered through power
cycles, off until first switched on; off leaves the pads as they are
([experiments 35](../experiments/35-release/README.md) and
[38](../experiments/38-release/README.md)).

- [ ] Optional: separate normal and overdub pad banks, so switching off
      restores the sounds you had before the chain took over (both banks
      saved in a card file, swapped only when the recorder is stopped).

## Take links and recording history

Done: `HISTORY.TXT` in every take folder
([format](history-format.md), [experiment 28](../experiments/28-take-history/README.md)).
The original design record is in [archive/history-design.md](archive/history-design.md).

- [x] A stem-collecting script: `tools/reaper/import_take.py` (1 November
      2026) walks the histories back from a take, copies every recording
      folder and pad sound, and reports the missing ones; `import.sh` asks
      which take and what to call the project.
- [x] DAW export: REAPER, by the same script, with the heard mix on top and
      each take's files placed where they sounded. The firmware does not
      record when a pad was started, so the script measures it: each earlier
      take's master is looked for in the master of the take that played it
      (cross-correlation, then a vote of half-second segments; the three
      offsets measured in the 2 October 2026 recordings are found to the
      sample). A pad played twice, looped or restarted is placed once, at
      its first start, and the levels heard are not recovered. Checked by
      `tests/tools/verify_import_take.py`; not yet tried on a card written
      by this firmware.

## Unused track files

A user asked for takes that keep only the tracks that were used. The
[unused track files findings](research/unused_track_files_findings.txt)
(18 October 2026) answer the feasibility questions from the stock code and
list the open questions for the requester.

- [ ] Leave unused channels out of a take. Recommended first: a mask filter
      at record start, with the channels marked on the panel (hold REC and
      press MUTE, or LEVEL + MUTE if the panel loses REC + MUTE 5) and
      optionally the rule "muted with no sends"; nothing is deleted, and
      stock's Master Only mode is the precedent. The automatic design
      (keep tracks that ever exceed -60 dB, from the stock per-lane peak
      hold, delete the rest inside RecStop before postprocess) is feasible
      as a second step, but the stock unlink costs seconds per long file on
      a FAT32 card (next to nothing on exFAT). Either needs the admission
      hook to accept a take with fewer than seven streams.

## Monitor output and MASTER

A user asked whether the MONITOR output could be fed from before the
MASTER knob. The [monitor independence findings](research/monitor_independence_findings.txt)
(18 October 2026) show that it cannot: the firmware sends one master
stream to one D/A converter, whose output feeds the MASTER jacks and, through
the analogue MONITOR knob, the MONITOR jack. The firmware never reads that
knob.

- [ ] Optional: a monitor feed on the AUX jacks, as a third AUX mode next
      to mono and stereo. One 12-byte call site at `0x202269f8` copies the
      master mix (inputs, pads, effects and playback) over the AUX blocks
      before the MASTER gain, so the AUX pair carries the mix without
      MASTER, COMP or the master limiter, for headphones through an
      external amplifier. Needs the limiter routines to treat the mode as
      stereo, a switch and LED pattern for the third state, one emulator
      suite and one bench experiment; the stereo send is unavailable while
      the mode is on.

## Browser configurator

**Confirmed requirement:** a web-based configurator to replace Zoom's editor.

- [ ] Agree supported computers and browsers and the editor functions needed.
- [x] Test whether browser MIDI with SysEx permission reaches the L6's
      endpoints: it does (the patcher's send-to-mixer, Chrome on macOS,
      experiment 40). Windows is untested.
- [ ] Connection and read-only settings first, then verified settings
      changes and pad configuration, then this firmware's features (AUX mode,
      chain on/off).

The [device helpers](../tools/device/) and the
[editor findings](research/editor_findings.txt) are starting points.

## Optional stereo AUX send

Done: a global mono/stereo mode switched by holding AUX 1 + AUX 2, AUX 1 left
and AUX 2 right, following channel pan, inputs only
([experiments 30–34](../experiments/30-stereo-aux/README.md)).

- [ ] Send mute in stereo: today AUX 1's mute mutes the pair and AUX 2's mute
      applies only in mono; decide whether that is right.
- [x] 0.3.0: the two AUX output limiters were independent, so in stereo a
      strong transient on one side moved the image while that side limited;
      the master pair's limiter is linked. Linked in
      [experiment 41](../experiments/41-linked-limiters/README.md) (two call
      sites in the DSP code) and measured on the jacks against 0.2.0
      ([AUX limiter findings](research/aux_limiter_link_findings.txt)).
- [ ] Optional: send pads or internal effects to the pair (needs new routing).
- [ ] Optional: switch the mode over MIDI (an NRPN pair; see the
      [AUX switch findings](research/aux_switch_findings.txt)) or from the
      configurator.

The scene proposal written before the build is in
[archive/stereo-aux-scenes.md](archive/stereo-aux-scenes.md).
