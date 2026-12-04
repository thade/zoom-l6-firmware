# Firmware source

## Release (0.1.0)

- `capture/master/`: the code in the release image.
  - `master_ref.c`, `master_ref.h`: the take chain (pads 1–4 play the last
    four takes) and `HISTORY.TXT`, with the recorder, worker and Main hooks.
  - `stereo_aux.c`, `stereo_aux.h`: the stereo AUX send and the AUX 1 + AUX 2
    mono/stereo switch.
  - `panel.c`: the EFX + PAN and AUX 1 + AUX 2 holds and their LED
    confirmation.
  - `usb_mode.c`, `usb_mode.h`: the optional USB stereo/multichannel
    profile, stereo MASTER routing and MID + LOW fallback hold, built only
    with `--usb-mode-switch` (see [USB input order](../docs/usb-reorder.md)).
  - `master_hooks.S`: entry adapters for the patched stock sites.
  - `master_query.c`: the read-only status query, in diagnostic (trial)
    builds only.
  - `stock.h`, `stock_target.h`: the stock addresses and access helpers.
    Each address is written `AT(v1.10, v1.20)`; the build chooses one with
    `-DL6_STOCK=110` or `120` (`tools/firmware/stock_target.py`).
- `capture/hook_macros.inc`, `capture/retention.h`: shared hook conventions.
- The link layout is `tests/fixtures/capture_source_reuse.ld` for v1.10 and
  `capture_source_reuse_v120.ld` for v1.20.

`tools/firmware/build_release.py` builds the image; see
[docs/architecture.md](../docs/architecture.md) for how the pieces fit.

## Research (not in the release)

- `capture/simple*`: the pre-compressor capture installed in experiments
  19–23.
- `capture/` (other files): the earlier capture-first designs and their
  emulator fixtures.
- `overdub/`: the first overdub prototype (pad management, publication).
- `diagnostics/`: hardware probes from experiments 4–18; `health_hooks.S`
  also carries the trial builds' status query.

Most research ELFs use emulator addresses and must not be installed. The
installable images are built only by `tools/firmware/build_release.py` and
`build_master_trial.py`.
