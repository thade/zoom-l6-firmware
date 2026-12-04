#!/usr/bin/env python3
"""Build the master-reference ELFs inside the consumed DSP source span.

The normal build is the reference only. The trial build adds the read-only
status query on the Editor parser and a worker stack measurement.
"""
import os,subprocess,sys
from pathlib import Path
import stock_target as stock
ROOT=Path(__file__).resolve().parents[2]
OUTPUT=ROOT/'src/capture/master/master-ref.elf'
TRIAL=ROOT/'src/capture/master/master-ref-trial.elf'
QUERY=['src/capture/master/master_query.c','src/diagnostics/health_hooks.S',
       '-DHEALTH_QUERY_CALLBACK=mr_query','-Wl,-u,health_parser','-DMR_STACK_PAINT=0x5ca1ab1eu']
DIAG=['-DPANEL_DIAG']   # experiment 37's panel diagnostics (with the query)
FLASH=['-DFLASH_DIAG']  # experiment 39's flash reads and anchor status (with the query)
STACK=['-DSTACK_DIAG']  # experiment 42's task stack headroom (with the query)
LINK=['-DAUX_LINK']     # the linked AUX limiter detectors (stereo builds; experiment 41)
# The zig cache lives in the repository (ignored) unless the caller sets one.
env=dict(os.environ)
env.setdefault('ZIG_LOCAL_CACHE_DIR',str(ROOT/'.zig-cache/local'));env.setdefault('ZIG_GLOBAL_CACHE_DIR',str(ROOT/'.zig-cache/global'))

def build(trial=False,root=ROOT,stereo=False,diag=False,flash=False,link=False,stack=False,usb_switch=False):
    """Build into root (a pinned build's temporary tree keeps its own ELF).
    stereo: link the stereo AUX hooks (an explicit choice, never implied).
    link: with stereo, the linked AUX limiter detectors (two patched sites in the DSP code)."""
    if link and not stereo:raise ValueError('the linked limiters need the stereo build')
    # The targeted stock version (stock_target.py): its addresses (stock_target.h)
    # and its layout. Sources from before the port ignore L6_STOCK and use
    # the v1.10 layout their own linker script gives.
    script=stock.TARGET['linker_script']
    if not (Path(root)/script).exists():
        if stock.VERSION!='1.10':raise FileNotFoundError(f'{script} is missing from {root}: a v{stock.VERSION} build needs it')
        script=stock.TARGETS['1.10']['linker_script']
    name=(TRIAL if trial else OUTPUT).stem+('-v120' if stock.VERSION=='1.20' else '')+('-stereo' if stereo else '')+('-diag' if diag else '')+('-flash' if flash else '')+('-link' if link else '')+('-stack' if stack else '')+('-usb-switch' if usb_switch else '')+'.elf'
    output=Path(root)/OUTPUT.parent.relative_to(ROOT)/name
    subprocess.run([sys.executable,'-m','ziglang','cc','-target','thumb-freestanding-eabihf',
        '-mcpu=cortex_m7+fp_armv8d16sp','-mfpu=fpv5-d16','-mfloat-abi=hard','-Os','-g','-ffreestanding',
        '-fno-builtin','-fno-stack-protector','-nostdlib','-Wall','-Wextra','-Werror',
        '-ffunction-sections','-fdata-sections',
        f'-Wl,-T,{script}',f"-DL6_STOCK={stock.VERSION.replace('.','')}",'-Wl,-e,mr_worker_entry','-Wl,--gc-sections',
        'src/capture/master/master_ref.c','src/capture/master/master_hooks.S',
        *[s for s in ('src/capture/master/panel.c',) if (Path(root)/s).exists()],   # absent before experiment 35
        *(['src/capture/master/stereo_aux.c'] if stereo else []),
        *(['src/capture/master/usb_mode.c','-DUSB_MODE_SWITCH'] if usb_switch else []),
        *(QUERY if trial else []),*(DIAG if diag else []),*(FLASH if flash else []),*(LINK if link else []),*(STACK if stack else []),
        '-o',str(output)],cwd=root,env=env,check=True)
    return output

if __name__=='__main__':print(build(),build(trial=True))
