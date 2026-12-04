# USB input order

This optional patch for the original LiveTrak L6 moves the stereo master
behind the ten numbered inputs sent to the computer. It supports Zoom's stock
v1.10 and v1.20, not the L6max. Current release builds use v1.20.
It can be built with the overdub and stereo AUX features, or
on its own. The automatic stereo builds also keep MASTER available to apps
that select two-channel USB.

The USB reorder patch is by Rich Seymour, using Thade O'Connor's firmware
research, container tools and emulator tests.

The new USB capture order is inputs 1 through 10, followed by MASTER L/R on
11/12. Left and right keep their order. USB playback from the computer, the
physical outputs and SD recording routing are not changed. Apps that capture
the first stereo pair will receive inputs 1/2 instead of the master, and saved
DAW input assignments may need updating. This first-pair behavior applies to
the fixed-order builds, not to the automatic builds' two-channel format.

## Stereo recording apps

The experimental automatic builds offer both stereo and multichannel
USB formats. If an app opens the stereo format, it receives MASTER L/R. If it
opens twelve channels, it receives inputs 1 through 10 and MASTER on 11/12.
The routing follows the format the host selects, not whether it runs iOS
or macOS.

This may let a stereo iOS app record the mix while a Mac DAW uses the numbered
inputs. An app can still open twelve USB channels and record only the first
two. That app would receive inputs 1/2, so automatic selection needs checking
with the apps you use.

On a Mac, the L6 may initially appear as two inputs and two outputs. Open
Audio MIDI Setup, select the L6 and choose a twelve-channel format under
Input. Choose a four-channel format under Output if you need both USB
playback pairs.

**Stereo-only fallback in the combined build.** Hold **MID** and **LOW**
together for 1.5 seconds.
If both lights blink for 2 seconds, stereo-only USB is selected. If both light
steadily, automatic stereo/multichannel USB is selected. The hold is available
about 4 seconds after power-on and does nothing while recording or finalizing
a take. The mixer saves the choice with its settings.

Switch the mixer off normally and on again to apply a saved change. The hold
does not interrupt the current USB connection. A cable reconnect alone has
not been verified to rebuild the USB profile. In automatic mode, apps can
choose either format without using the hold or restarting the mixer.

Stereo-only USB has two recording and two playback channels. USB playback
3/4 is unavailable in that mode. Automatic mode offers two or twelve recording
channels and two or four playback channels. Its stereo recording format is
24-bit PCM; twelve-channel recording also offers 32-bit float. All are 48 kHz.
The physical outputs and SD recording routing are unchanged.

The fallback hold is only in the combined build. To build automatic USB
without overdub, take history or stereo AUX, see
[Build standalone automatic USB](#build-standalone-automatic-usb).

Build the combined variant with:

```sh
python tools/firmware/build_release.py --usb-mode-switch
```

The output is `release/0.4.0-usb-mode-switch/L6.BIN`, with its own manifest,
checksum and recipe. It includes overdub and stereo AUX. It does not replace
either existing USB-reorder build or the browser patcher's release. A mixer
without a saved stereo-only choice starts in automatic mode.

Run its offline checks with:

```sh
L6_STOCK=1.20 PYTHONPATH=tests/emulation:tools/firmware .venv/bin/python -m verify_usb_mode_switch
```

On 3 December 2026, the seven offline groups passed. They execute the stock
USB worker's six startup requests, descriptor construction, stereo MASTER and
multichannel capture in float32 and PCM24, ring wrap, panel messages and the
settings-save preparation. They also check playback, recorder buffers, boot
loading and recipe reconstruction. They do not model host enumeration or
physical flash programming.

On 4 December 2026, a user running the v1.10 combined build reported an iOS
recording with a mono signal on channel 3, a stereo signal on channel 4
(inputs 5/6), and the L6 effects.
They selected "Other Device" when iOS prompted them, without using the
stereo-only fallback. The app and iOS version were not recorded.

On the same date, the user reported that Mac multichannel recording worked
after changing the format in Audio MIDI Setup. The Mac had initially shown
two inputs and two outputs. The selected bit depth, app and macOS version
were not recorded.

The MID + LOW hold, persistence across power-off, and USB playback in this
variant have not been documented as checked on hardware.

## Status

On 17 November 2026, Rich Seymour reported checking numbered inputs, onboard
FX and level controls on an L6 with the reorder-only patch. The USB format
was not recorded. SD recording, master 11/12, USB playback and long-running
operation have not been documented as checked on hardware.

The fixed-order combined image with overdub and stereo AUX has not been
tested on hardware. The separate mode-switch build's iOS and Mac results are
described above. All USB-reorder variants remain experimental.

On 17 November 2026, the v1.10 reorder-only verifier passed nine offline groups.
The combined release verifier passed seven groups, including the original
reset/scatter loader and both USB sample formats. The full release regression
passed 53 groups with this option's checks included; the default v0.3.1 image
kept its published hash.

On 4 December 2026, the USB checks passed against v1.20, including native
profile requests, stereo MASTER, multichannel capture, panel controls and
the original reset and scatter loader. The full release regression also
reproduced the pinned 0.4.0 image and the earlier v1.10 images.
The v1.20 USB builds have not been
tested on hardware. The v1.10 standalone automatic build still reproduces
its earlier image.

This is unofficial firmware. Zoom's firmware licence restricts modification
and reverse engineering. The upstream project reports recovery tests with its
own broken firmware, but those are not a guarantee of recovery for this image.

## Build with overdub and stereo AUX

Follow [setup](setup.md) to obtain the stock firmware and prepare the Python
environment, then run:

```sh
python tools/firmware/build_release.py --usb-inputs-first
```

The result is `release/0.4.0-usb-inputs-first/L6.BIN`, with its own manifest,
checksum file and recipe. The flag is off by default. It does not replace
the pinned release, change the browser patcher's recipes or add a runtime
switch on the mixer. The firmware version displayed by the L6 is unchanged.

The combined build applies the twelve source edits before the DSP is
compressed, alongside the two linked AUX limiter patches. It uses the same
overdub/AUX code as the default release. Its output hash differs from the
reorder-only image below.

Verify the combined build with:

```sh
L6_STOCK=1.20 PYTHONPATH=tests/emulation:tools/firmware .venv/bin/python -m verify_usb_reorder_release
```

The check compares it with the pinned default release, executes the original
reset and scatter loading, checks capture and playback in both USB formats,
and compares recorder and physical-output buffers through three DSP blocks.
It also rebuilds the recipe and checks that the two CLI outputs are separate
and the hosted patcher files stay unchanged. These are offline checks.

## Build standalone automatic USB

This build changes only USB capture order, the selected USB profile and the
stereo capture source. It has no overdub, take history, stereo AUX, fallback
hold, added task or added allocation. It uses the same automatic format
choices as the v1.10 combined build tested on iOS and Mac.

Follow [setup](setup.md) to obtain the stock firmware and prepare the Python
environment. These commands do not need a compiler:

```sh
L6_STOCK=1.20 PYTHONPATH=tests/emulation:tools/firmware .venv/bin/python -m verify_usb_auto_stereo
PYTHONPATH=tools/firmware .venv/bin/python -m build_usb_reorder --auto-stereo
```

The builder writes `deployment/usb_reorder_auto_stereo_v120/L6.BIN`, its manifest
and `SHA256SUMS`. The original reorder-only output is left alone. Nothing
opens a device or copies the result to a card.

On 4 December 2026, seven standalone offline groups passed. They check the
native USB profiles, stereo MASTER, multichannel input order, both sample
formats, partial blocks, ring wrap, playback, recorder and physical-output
buffers, image isolation and separate build outputs. The combined verifier
also compares its automatic-mode requests and audio with this image.
This standalone image has not yet been tested on hardware.

Standalone automatic USB v1.20 SHA256:

```text
28f8dd3238f17e1eaf80b43220b20cef39d7f2bd3829c0f90eef2ead7816907b
```

To build the earlier v1.10 standalone image, set `L6_STOCK=1.10` on the
builder command. It writes `deployment/usb_reorder_auto_stereo/L6.BIN`.
Its SHA256 remains:

```text
2c5623a354e4ce90e62a82c7b680ef4f268b099152e95f5fc2a41a85b79c0330
```

## Build and verify the fixed reorder-only patch

Follow [setup](setup.md) to obtain the stock firmware and prepare the Python
environment. Only Capstone, Unicorn and pyelftools are needed for these checks;
there is no compiler or Ghidra requirement.

From the repository root, run:

```sh
L6_STOCK=1.20 PYTHONPATH=tests/emulation:tools/firmware .venv/bin/python -m verify_usb_reorder
PYTHONPATH=tools/firmware .venv/bin/python -m build_usb_reorder
```

The verifier writes `analysis/usb_reorder_verification.json`. The builder
refuses any input other than the exact stock image for the selected version,
including an already-patched image. It writes:

- `deployment/usb_reorder_v120/L6.BIN`
- `deployment/usb_reorder_v120/manifest.json`
- `deployment/usb_reorder_v120/SHA256SUMS`

Nothing in either command opens USB or MIDI devices or writes to a card.
This command does not add overdub, take history or stereo AUX.

Set `L6_STOCK=1.10` on the builder command to reproduce
`deployment/usb_reorder/L6.BIN`. Its SHA256 remains:

```text
06d188db803e738dece04b0bf73f0e921c9fab95c9f460971d4f62f14bdfef9b
```

## Implementation

This section describes the fixed reorder-only build. The automatic
standalone build adds the three MAIN edits described at the end.
Addresses in this section are for v1.10. The version map in
`tools/firmware/stock_v120_map.json` translates them for v1.20, and each
builder checks the original instruction bytes before patching.

The normal DSP callback at `0x2022a790` eventually runs the USB interleaver
at `0x20229538` through `0x20229b74`. That interleaver copies twelve planar
64-frame buffers into the interleaved USB staging buffer at `0x200180b4`.
The original order is master left, master right, then the ten input lanes.
The input and master identities were checked against the recorder's twelve
lanes while executing the complete DSP callback.

The reorder changes the source addresses in twelve existing MOVW instructions.
The source-lane permutation, using zero-based indices, is
`2,3,4,5,6,7,8,9,10,11,0,1`. These are address changes, not new processing
instructions, extra copies, hooks or task allocations.

For the reorder-only build, the stock scatter-loader entry at `0x800a691c` copies this code from
`0x800a9408` to `0x20220000`. The builder patches that existing source span,
without repacking or replacing the loader. Sixteen file bytes change.
The package checksum is recalculated and happens to stay the same because
the instruction-byte changes have a zero net sum. All other firmware bytes,
including descriptors, versions, panel code and voice data, are unchanged.
The manifest lists every patched instruction and file offset.

The common USB capture wrapper at `0x8003b280`, its float/PCM converters and
its transmit-ring claim and commit routines remain stock. The normal USB
profile advertises 48 kHz float32 and PCM24, both in four-byte sample slots.
USB descriptors have no individual channel-name strings in the inspected
normal profile, so this patch reorders the actual samples rather than names.

## Verification

The focused verifier checks:

- Distinct markers for all twelve channels and every frame in a block.
- Exact USB transmit permutation in float32 and PCM24, including split writes
  across the end of the ring and inactive USB.
- Unchanged four-channel USB playback in both formats, including ring wrap.
- Three complete normal DSP callbacks through the recorder ring's wrap.
  The mixer state, all twelve recorder lanes, physical-output buffers and USB
  return buffers match stock while the capture samples are reordered.
- Loading the actual patched code with the original copy routine and rejection
  of an already-patched source image.

The existing USB ring suite also passed 22 groups covering 600 format/timing
cases and 616 wrap/inactive cases. It can be rerun with:

```sh
PYTHONPATH=tests/emulation:tools/firmware .venv/bin/python -m verify_usb_ring_bounds
```

That research suite is for v1.10. The focused USB suites above also execute
the v1.20 capture and playback paths.

The tests use synthetic audio inputs, negotiated USB state and kernel
critical-section effects. Effects processing is idle. ARM MAX supplies the
instructions used by the stock DSP; it is not a hardware timing model.
Alternate audio callbacks are not changed or exercised by the focused suite.
The SD comparison is of recorder buffers, not filesystem or physical card IO.

Before normal use of the combined image, a controlled hardware trial still
needs to confirm each numbered input and master pair, both USB formats,
simultaneous SD recording, USB reconnects, unchanged playback and analog
output, overdubbing and stereo AUX.

## Optional USB mode implementation

The mode-switch variant uses the same twelve DSP source edits as the fixed
reorder. Three additional MAIN calls go through small C wrappers. The audio
call at `0x8001079c` offsets the source by ten samples only when the negotiated
capture format has two channels. Stock's stereo extractor then copies MASTER
from slots 11/12 of each twelve-sample frame. A saved preference cannot change
the routing of an already negotiated stream.

The USB worker's start calls at `0x80046b06` and `0x80046ca2` select existing
stock profiles before the native start routine copies the request. Automatic
mode maps `089E` to `089F` and `088E` to `088F`, which offer stereo and
multichannel formats. Stereo-only mode maps those four IDs to `089D` or
`088D`. Other profile IDs pass through. The native descriptor tables,
controller setup and stop routines are not patched.

An aligned spare settings word at `CONFIG+0x312` holds `6996` for stereo-only;
all other values select automatic mode. The normal settings-save request
copies it into the flash image. MID and LOW are keys 14 and 15 in the same
panel key group, with no stock runtime combination or long press. The
variant adds them to the existing hold detector and uses their select LEDs
for confirmation.

The standalone automatic build does not use those wrappers or the hold.
It changes the worker's two profile-selection immediates at `0x800460da`
and `0x800469ce` to select `088F` and `089F`. At `0x8003b29a`, the stereo
extractor's four-byte `movw r7,#0` becomes `movs r7,#0; adds r5,#40`.
This moves the stereo source to MASTER without changing the instruction
span. The following stock `movs r1,#0` replaces the flags, and the later
`movt r7,#0x2000` sets the scratch-buffer base as before. This branch runs
only for two-channel capture. All descriptor tables and the original
scatter loader remain stock.
