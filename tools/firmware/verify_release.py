#!/usr/bin/env python3
"""Build and check the release from a fresh clone. No device access.

Needs the stock image at Reference/L6_v1.20_E/L6.BIN (docs/setup.md). Builds
the emulator fixtures the release suites run on, builds the release image
(which must reproduce its published hash once pinned), then runs, against
Zoom's v1.20 (L6_STOCK=1.20):
  verify_master_everyday       the exact image: sites, boot, the patcher recipe
  verify_master_ref_everyday   take chain and history groups on the release link
  verify_stereo_aux_hooks_everyday  stereo AUX and switch groups on the release link
  verify_long_uptime           timers and counters 24.9 and 49.7 days after power-on, and at their wraps
  verify_aux_limiter           the two AUX limiter blocks of the copied DSP code, stock and patched
  verify_usb_reorder_release        optional USB order, boot, audio buffers and separate CLI outputs
  verify_usb_mode_switch            automatic stereo/multichannel USB and the panel fallback
  verify_usb_auto_stereo            stock-only automatic stereo/multichannel USB
  verify_patcher               the browser patcher's JavaScript under Node (skipped without Node)
With Reference/L6_v1.10_E/L6.BIN present, in a clone with the release tags,
it also runs verify_master_everyday against v1.10: the images of experiments
26 to 36, 38, 40, 41 and 43 rebuild byte for byte, and
the current sources built for v1.10 still give the 0.3.1 image. Otherwise
this check is skipped. The result lists every check or case that was skipped
and why.
Takes a few minutes.
"""
import json,os,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools/firmware'))
from stock_target import TARGETS
ENV=dict(os.environ,PYTHONPATH=os.pathsep.join(filter(None,[str(ROOT/'tools/firmware'),str(ROOT/'tools/device'),
                                                              os.environ.get('PYTHONPATH')])))
# Research fixtures the rigs load; their code holds v1.10 addresses and the
# release checks use them only with that code switched off.
FIXTURES=(['tools/firmware/build_overdub_prototype.py'],['tools/firmware/build_extra_capture.py'],
          ['tools/firmware/build_extra_capture.py','--layout','placement'],
          ['tools/firmware/build_extra_capture.py','--layout','placement','--startup-fixture'])
SUITES=('verify_master_everyday.py','verify_master_ref_everyday.py','verify_stereo_aux_hooks_everyday.py',
        'verify_long_uptime.py','verify_aux_limiter.py','verify_usb_reorder_release.py',
        'verify_usb_mode_switch.py','verify_usb_auto_stereo.py','verify_patcher.py')

def run(args,cwd=ROOT,stock=None):
    env=dict(ENV,L6_STOCK=stock) if stock else {k:v for k,v in ENV.items() if k!='L6_STOCK'}
    r=subprocess.run([sys.executable,*args],cwd=cwd,env=env,text=True,capture_output=True)
    if r.returncode:sys.exit(f'FAILED (stock {stock or "default"}): {" ".join(args)}\n{r.stdout[-2000:]}{r.stderr[-4000:]}')
    return r.stdout

def last(text):return json.loads(text.strip().splitlines()[-1])

def main():
    if not (ROOT/TARGETS['1.20']['source']).exists():
        sys.exit(f"Missing {TARGETS['1.20']['source']}: download Zoom's L6 v1.20 first (docs/setup.md)")
    start=time.time()
    for args in FIXTURES:run(args)
    built=last(run(['tools/firmware/build_release.py'],stock='1.20'))
    results={s:last(run([s],cwd=ROOT/'tests/emulation',stock='1.20')) for s in SUITES}
    # The earlier images build from their tags: a ZIP download or shallow
    # clone has none, so the check is skipped there too.
    tags=subprocess.run(['git','rev-parse','--verify','--quiet','v0.3.0^{commit}'],cwd=ROOT,capture_output=True).returncode==0
    if not (ROOT/TARGETS['1.10']['source']).exists():earlier=dict(passed=True,groups=0,skipped=f"no {TARGETS['1.10']['source']}")
    elif not tags:earlier=dict(passed=True,groups=0,skipped='no release tags (a ZIP download or shallow clone)')
    else:earlier=last(run(['verify_master_everyday.py'],cwd=ROOT/'tests/emulation',stock='1.10'))
    skipped={k:v['skipped'] for k,v in [*results.items(),('v110_images',earlier)] if v.get('skipped')}
    print(json.dumps(dict(passed=all(r.get('passed') for r in [*results.values(),earlier]),release=built,
        groups={k:v.get('groups') for k,v in results.items()},v110_images=earlier,skipped=skipped,
        seconds=round(time.time()-start)),indent=1))
if __name__=='__main__':main()
