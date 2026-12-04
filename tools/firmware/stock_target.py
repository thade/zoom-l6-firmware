"""The stock firmware a build or check targets: Zoom's L6 v1.10 or v1.20.

Chosen by the environment variable L6_STOCK ('1.10', the default, or
'1.20') when this module is first imported, so one process works on one
version. Every older tool and experiment was written for v1.10 and keeps
working unchanged under the default. The release tools set L6_STOCK
themselves (build_release.py, verify_release.py, build_master_trial.py).

S(address) turns a v1.10 address into the targeted version's: unchanged for
v1.10, and for v1.20 from the reviewed map stock_v120_map.json (written by
stock_map.py from both images) with the hand-checked entries in MANUAL
taking precedence. An address the map does not cover raises KeyError, so a
check that needs it fails instead of running against the wrong address.
F(offset) does the same for a file offset inside MAIN.

Values that are not a translation (the scatter-table layout, the span the
release reuses, instruction bytes that changed) are in TARGET.
"""
import json,os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BIAS=0x80000e00
VERSIONS=('1.10','1.20')
VERSION=os.environ.get('L6_STOCK','1.10')
if VERSION not in VERSIONS:raise SystemExit(f'L6_STOCK={VERSION!r}: expected one of {", ".join(VERSIONS)}')

TARGETS={
 '1.10':dict(
    source='Reference/L6_v1.10_E/L6.BIN',
    sha='64f1f36b8383176b5d841911fbf3c16205139a313ee88be906f313b1a98a33fb',
    zip='L6_v1.10_E.zip',trailer=b'0110',
    main_length=0xb5ae4,              # MAIN length trailer at 0x2851f8
    scatter=(0x800a9408,0x20220000,0xd6dc,0x80079498),   # the DSP record
    table_tail=0x800a691c,table_end=0x800a695c,table_limit=0x800a6980,
    table_end_literal=0x80001990,decompress=0x80001994,zero=0x800794a8,
    code_start=0x800a9688,globals_start=0x800b0a00,globals_limit=0x800b1180,
    linker_script='tests/fixtures/capture_source_reuse.ld',
    # Instruction bytes the release displaces where they differ between versions.
    stop_cursor='40f6c852',mono_pan_veneer='01230af0b5bd',
    config_low=0x0dc8,
    ring_frames=240000,         # the recorder's ring per lane (movw/movt at 0x800121ce)
    ring=0x81429800,            # its fixed base: twelve lanes ending the far zeroed region (stream reader 0x8001903e)
    usb_events=(0xa2,0xa3),     # Main category 2: the delayed USB stop and start (File Transfer Mode)
    midi_clock_events=(0xa0,0xa1),   # Main category 2: MIDI clock detected and lost
    card_test=None,            # v1.20's SD card test state byte (none in v1.10)
    unassigned_spans=((0x80960078,0x80bb9400),(0x81f26000,0x82000000))),
 '1.20':dict(
    source='Reference/L6_v1.20_E/L6.BIN',
    sha='0517813eca54f29f6bb70d2010d9b34642c16613bea3e7c8c9e6d73bf1c5ba60',
    zip='L6_v1.20_E.zip',trailer=b'0120',
    main_length=0xb72ec,
    scatter=(0x800aac08,0x20220000,0xd6e4,0x8007ab58),
    table_tail=0x800a8000,table_end=0x800a8040,table_limit=0x800a8080,
    table_end_literal=0x80001990,decompress=0x80001994,zero=0x8007ab68,
    # The same offsets into the DSP source span as v1.10 (+0x280, +0x75f8, +0x7d78).
    code_start=0x800aae88,globals_start=0x800b2200,globals_limit=0x800b2980,
    linker_script='tests/fixtures/capture_source_reuse_v120.ld',
    stop_cursor='4df6c852',mono_pan_veneer='01230af045bf',
    config_low=0xddc8,
    ring_frames=288000,         # 6 s at 48 kHz (0x8001257e); v1.10 had 5 s
    ring=0x81235800,            # twelve 6 s lanes, ending the far zeroed region at 0x81f64800 (0x800193ee)
    # v1.20 inserted two category 2 codes (0x37, 0x38: the card test), so
    # every code from 0x37 moved by 2 (Main's bound 0xa4 -> 0xa6).
    usb_events=(0xa4,0xa5),midi_clock_events=(0xa2,0xa3),
    # The SD card test state, new in v1.20: 1 or 2 while a quick or full test
    # runs (set at 0x80009f9a), 0xff once start-up is done (0x80008518, which
    # start-up reaches from 0x8001b652) or a test ends (0x800084d8). The
    # UI record request (0x80036488) refuses while it is 0, 1 or 2; the play
    # request and RecPlayCtl's callbacks also read it (through 0x80008508).
    card_test=0x800e2f0c,
    unassigned_spans=((0x8084d4f8,0x809c5400),(0x81f64800,0x82000000))),
}
TARGET=TARGETS[VERSION]
SOURCE=ROOT/TARGET['source']
STOCK_SHA=TARGET['sha']
MAIN_END=0x200+TARGET['main_length']   # file offset where MAIN's code and data end

# Reviewed by hand (2 December 2026, docs/research/firmware_v120_findings.txt):
# addresses the generator leaves out or where its answer needed a check.
MANUAL={
    # The release's own layout in the reused DSP source span (TARGET), not a
    # translation: the span's bytes moved by up to 8 between versions.
    0x800a9688:0x800aae88,0x800b0a00:0x800b2200,0x800b1180:0x800b2980,
    # Image start and the scatter-loader entry the boot checks start from.
    0x80001000:0x80001000,0x80001401:0x80001401,
    # Veneers: the table grew by 0x88 below 0x80002878 and 0x90 from 0x80002ac0.
    0x80002878:0x80002900,0x80002ac0:0x80002b50,
    # The UI record/play request handlers gained a call at entry in v1.20
    # (0x80008508, before the stock checks): entries and the calls they make.
    0x80034e58:0x800363e8,0x80034e5c:0x800363f0,
    0x80034f40:0x80036488,0x80034f44:0x80036492,0x80034f4c:0x8003649a,
    0x80034fc0:0x800364ee,0x80034fc6:0x800364f4,0x80035030:0x8003655c,
    # RecPlayCtl requests: v1.20 inserts one more before RecStart's
    # (0x8004ccd8, posting 0x8004cfd1). RecStart's request posts 0x8004d061
    # and RecStop's 0x8004d101, as v1.10's post 0x8004b9a1 and 0x8004ba41.
    0x8004b6d8:0x8004cd20,0x8004b708:0x8004cd50,0x8004b718:0x8004cd60,0x8004b74a:0x8004cd92,
    # Fields reached only as CONFIG+offset (CONFIG 0x80440dc8 -> 0x8032ddc8;
    # the offsets are unchanged in the code that uses them).
    0x804430d8:0x803300d8,0x80443154:0x80330154,0x8044337f:0x8033037f,
    # RAM data starts after the image: record destinations and their ends.
    0x801f5400:0x800e2400,0x801f5401:0x800e2401,0x80bb93ff:0x809c53ff,
    # The take folder path and the recorder's admission words (shifts -0x113000
    # and -0x112ba0, as every reference around them).
    0x8060ff80:0x804fcf80,0x8077ce70:0x8066a2d0,0x8077e87c:0x8066bcdc,0x808cb600:0x807b8a60,
    # The stock heap: from the end of the zeroed data to the next record.
    0x808e2fe0:0x807d0460,0x8095ffd8:0x8084d458,
    # Not stock: scratch memory the suites use, unused in both images
    # (DTCM above its data, the gap below the DSP code, the far heap).
    0x2003f000:0x2003f000,0x20020000:0x20020000,0x20021000:0x20021000,0x20022000:0x20022000,
    0x20023000:0x20023000,0x20023100:0x20023100,
    0x20024000:0x20024000,0x20026000:0x20026000,0x20030000:0x20030000,
    0x20210000:0x20210000,0x2021fff0:0x2021fff0,0x80f00000:0x80f00000,
    # DTCM data: every reference into DTCM data kept its address, and the
    # initialized DTCM bytes are identical.
    0x20001001:0x20001001,0x20013e00:0x20013e00,0x20013f00:0x20013f00,
    0x20015e10:0x20015e10,0x20015e2c:0x20015e2c,0x20015e4c:0x20015e4c,
    # The UTF-16 string 'Work' (its 10 bytes occur once in v1.20).
    0x800a32e0:0x800a4a50,
    # The DSP code's fabsf veneer moved with the veneers at its end (+8),
    # and the first address past the DSP code.
    0x2022d63a:0x2022d642,0x2022e000:0x2022e000,
}

_map=None
def S(address):
    """address (v1.10) in the targeted version."""
    global _map
    if VERSION=='1.10':return address
    if address in MANUAL:return MANUAL[address]
    if _map is None:
        _map={int(k,16):int(v[0],16) for k,v in json.loads(Path(__file__).with_name('stock_v120_map.json').read_text())['map'].items()}
    try:return _map[address]
    except KeyError:raise KeyError(f'{address:#010x} has no reviewed v1.20 address (tools/firmware/stock_map.py, stock_target.MANUAL)') from None

def F(offset):
    """A file offset inside MAIN (v1.10) in the targeted version."""
    return S(offset+BIAS)-BIAS

def require_version(version):
    if VERSION!=version:raise SystemExit(f'this needs stock v{version}: run it with L6_STOCK={version} (now {VERSION})')

def after_startup(uc):
    """Stock RAM as start-up leaves it, where an emulation rig that loads only
    MAIN (no scatter, no start-up) would otherwise see a state that refuses
    takes: v1.20's SD card test state byte, set to 0xff (no test running)."""
    if TARGET['card_test'] is not None:uc.mem_write(TARGET['card_test'],b'\xff')

class lazy:
    """A value made when first used. The emulation rigs the release checks
    share with older research compute research plans when imported; those
    plans hold only on v1.10, where their fixtures are linked, and the
    release checks on v1.20 never use them."""
    def __init__(self,make,*args):self._make,self._args,self._value=make,args,None
    def _get(self):
        if self._make:self._value=self._make(*self._args);self._make=None
        return self._value
    def __getitem__(self,key):return self._get()[key]
    def __iter__(self):return iter(self._get())
    def __len__(self):return len(self._get())
    def __contains__(self,key):return key in self._get()
    def __getattr__(self,name):
        if name.startswith('_'):raise AttributeError(name)
        return getattr(self._get(),name)
