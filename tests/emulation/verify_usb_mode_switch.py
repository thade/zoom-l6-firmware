#!/usr/bin/env python3
"""Execute the optional USB mode switch and native stereo audio offline."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from build_master_trial import trial, MODES
from build_usb_reorder import patch as standalone_patch
from build_deployment_probe import ROOT, SOURCE, digest, validate
from verify_usb_memory_providers import (
    initialized, select, construct, PROFILES, PIDS, worker_request as native_worker_request,
)
from verify_usb_ring_bounds import metadata_cases
from verify_usb_reorder import Native, marker_pack, transmit, playback, full_dsp, permute
from verify_usb_reorder_release import boot
from verify_stereo_aux_hooks import Panel, KEY_GROUP, LED
import recipe as recipes
from stock_target import S, MAIN_END

MODE=S(0x80440dc8)+0x312
STEREO=b'\x96\x69'
MAGIC=0x4c365553
PACKET=S(0x20023000)
STATE=0x21010000


class Mixer(Native):
    def run(self, address, args=()):
        return self.invoke(address,args)


def worker_request(plan, selector, setting):
    """Execute the worker's real request construction and both patched calls."""
    def prepare(m):
        pack=plan['pack']
        m.uc.mem_write(pack['jumps']['candidate_code_start'],pack['code'])
        m.uc.mem_write(pack['jumps']['globals_start'],bytes(plan['globals_bytes']))
        for p in plan['patches']:
            m.uc.mem_write(p['site'],bytes.fromhex(p['patch']))
        m.uc.mem_write(MODE,setting)
    return native_worker_request(selector,prepare)[1]


def profiles(image, plan):
    standalone,_=standalone_patch(SOURCE.read_bytes(),auto_stereo=True)

    def prepare(m):
        m.uc.mem_write(S(0x80001000),standalone[0x200:MAIN_END])

    pids=(0x89f,0x88f,0x89e,0x88e,0x89d,0x88d)
    for selector,pid in enumerate(pids,5):
        normal=worker_request(plan,selector,bytes(2))
        assert normal==native_worker_request(selector,prepare)[1]
        compatible={0x89e:0x89f,0x88e:0x88f}.get(pid,pid)
        assert struct.unpack_from('<H',normal,4)[0]==compatible
        for setting in (b'\x96\0',b'\0\x69',b'\xff\xff'):
            assert worker_request(plan,selector,setting)==normal
        stereo=worker_request(plan,selector,STEREO)
        expected=0x88d if pid in (0x88f,0x88e,0x88d) else 0x89d
        assert struct.unpack_from('<H',stereo,4)[0]==expected
        assert normal[:4]+normal[6:]==stereo[:4]+stereo[6:]
        for flag in (0,1):
            m=initialized()
            select(m,PROFILES[PIDS.index(compatible)],flag)
            formats=metadata_cases(m)
            assert {b[1] for rate,a,b in formats}==({2,12} if compatible in (0x88f,0x89f) else {2})
            if compatible==0x89f:
                assert {b for rate,a,b in formats}=={(0,2,24,4),(0,12,24,4),(1,12,32,4)}
            construct(m,0,False)
            m=initialized()
            select(m,PROFILES[(7 if expected==0x88d else 8)],flag)
            formats=metadata_cases(m)
            assert {a[1] for rate,a,b in formats}=={2}
            assert {b[1] for rate,a,b in formats}=={2}
            assert {rate for rate,a,b in formats}=={48000}
            construct(m,0,False)
    # Startup failures must retain stock's return value.
    m=Mixer(image)
    request=S(0x20022000)
    for result in (0,1):
        m.uc.mem_write(request,bytes(0x8c))
        m.hooks[S(0x8003b5a8)]=lambda args: result
        assert m.invoke(plan['pack']['names']['usb_start'],[request])==result


def audio(image, baseline):
    stock,_,_=marker_pack(baseline)
    mixer,_,_=marker_pack(image)

    def resume(args):
        mixer.reached_return=True
        mixer.uc.emu_stop()

    mixer.hooks[S(0x800107a0)]=resume
    for floating in (False,True):
        for cursor in (0,96,127):
            for frames in (0,1,3,4,63,64):
                old=transmit(stock,floating,cursor,frames=frames)
                expected=b''.join(old[f*48:f*48+8] for f in range(frames))
                for setting in (bytes(2),STEREO):
                    mixer.uc.mem_write(MODE,setting)
                    actual=transmit(mixer,floating,cursor,channels=2,frames=frames,entry=S(0x8001079c))
                    assert actual==expected
                    # A saved change must not alter an already negotiated stream.
                    actual=transmit(mixer,floating,cursor,frames=frames,entry=S(0x8001079c))
                    assert actual==permute(old+bytes((64-frames)*48))[:frames*48]
            assert transmit(mixer,floating,cursor,False,channels=2,entry=S(0x8001079c)) is None
        for cursor in (0,96):
            assert playback(image,floating,cursor)==playback(baseline,floating,cursor)
    for old,new in zip(full_dsp(baseline),full_dsp(image)):
        assert new[0]==permute(old[0])
        assert new[1:]==old[1:]


def panel(image, names):
    m=Mixer(image)
    m.put(names['mr_state'],STATE)
    m.put(names['mr_main_ready'],1001)
    posts,saves=[],[]
    m.hooks[S(0x80020ca0)]=lambda args: posts.append(args[:5]) if args[0]==3 else None
    m.hooks[S(0x8001fb80)]=lambda args: 0
    m.hooks[S(0x80006ab8)]=lambda args: saves.append(m.raw(MODE,2))
    m.hooks[S(0x80076950)]=lambda args: 0
    m.hooks[S(0x800763d8)]=lambda args: 0
    keys=Panel(m)

    def poll(t):
        m.put(S(0x801f9050),t)
        m.invoke(names['panel_poll'],[])

    def receive(magic):
        def packet(args):
            m.uc.mem_write(args[0],struct.pack('<5I',3,magic,0,0,0))
            return 7
        m.hooks[S(0x80020690)]=packet
        assert m.invoke(names['mr_main_receive'],[PACKET])==7

    # Real panel messages and stock key reads; one event per hold, either order.
    keys.press(14);keys.press(15)
    for t in range(1500,2001,25):poll(t)
    assert not posts
    keys.release(14);keys.release(15)
    for t in (2025,2050,2075):poll(t)
    start=5000
    for pair,magic in (((14,15),MAGIC),((16,17),0x4c364158),((18,19),0x4c364348)):
        assert KEY_GROUP[pair[0]][0]==KEY_GROUP[pair[1]][0]
        for order in (pair,pair[::-1]):
            posts.clear()
            keys.press(order[0])
            for t in range(start,start+150,25):poll(t)
            keys.press(order[1])
            for t in range(start+150,start+1650,25):poll(t)
            assert not posts
            poll(start+1650)
            assert [p[1] for p in posts]==[magic]
            for t in range(start+1675,start+3500,25):poll(t)
            assert len(posts)==1
            keys.release(order[0]);keys.release(order[1])
            for t in (start+3500,start+3525,start+3550):poll(t)
            start+=4000
    # Main saves the preference and confirms it without changing negotiated USB.
    m.uc.mem_write(S(0x80212e0d),b'\x0c')
    for value in (1,0):
        m.uc.mem_write(S(0x80578ebc),bytes([value]))
        if not value:m.put(S(0x80578ec0),1)
        receive(MAGIC)
        assert not saves and m.raw(MODE,2)==bytes(2)
    assert struct.unpack('<I',m.raw(names['usb_refused'],4))[0]==2
    m.put(S(0x80578ec0),0)
    receive(MAGIC)
    assert saves==[STEREO] and m.raw(S(0x80212e0d),1)==b'\x0c'
    assert m.raw(LED(2),2)==m.raw(LED(3),2)==b'\x10\x01'
    # Execute stock's save preparation, rather than assuming these bytes are
    # inside the persisted global block. Flash programming remains unmodelled.
    save=m.hooks.pop(S(0x80006ab8))
    m.invoke(S(0x80006ab8),[])
    assert m.raw(S(0x804439a0)+0xf2a,2)==STEREO
    m.hooks[S(0x80006ab8)]=save
    m.uc.mem_write(S(0x804430d8),b'\x03')
    m.put(S(0x801f9050),struct.unpack('<I',m.raw(S(0x801f9050),4))[0]+2000)
    m.invoke(names['panel_restore'],[])
    assert m.raw(LED(2),2)==bytes(2) and m.raw(LED(3),2)==b'\x10\0'
    receive(MAGIC)
    assert saves==[STEREO,bytes(2)]
    assert m.raw(LED(2),2)==m.raw(LED(3),2)==b'\x10\0'
    # The other persisted mode bytes are not used by the USB setting.
    assert m.raw(S(0x80440dc8)+0x30d,4)==bytes(4)


def main():
    baseline,_,before,_=trial('release')
    image,_,report,plan=trial('release',usb_mode_switch=True)
    assert digest(baseline)==MODES['release']['sha']
    assert report['version']==before['version']+'-usb-mode-switch'
    assert report['usb_mode_switch'] and report['expected_sha256'] is None
    assert {p['site'] for p in plan['patches'] if p['adapter'].startswith('usb_')}=={
        S(0x8001079c),S(0x80046b06),S(0x80046ca2)}
    validate(image)
    boot(image,report,plan['pack'])
    profiles(image,plan)
    audio(image,baseline)
    audio(standalone_patch(SOURCE.read_bytes(),auto_stereo=True)[0],baseline)
    panel(image,plan['pack']['names'])
    recipe=recipes.make(SOURCE.read_bytes(),image,plan['pack'],report['version'])
    assert recipes.rebuild(SOURCE.read_bytes(),recipe)==image
    assert recipes.stock_bytes(SOURCE.read_bytes(),recipe)==0
    shelf=ROOT/'patcher/recipes'
    published={p.name:p.read_bytes() for p in shelf.iterdir() if p.is_file()}
    env=dict(os.environ,PYTHONPATH=os.pathsep.join((str(ROOT/'tools/firmware'),str(ROOT/'tests/emulation'))))
    with tempfile.TemporaryDirectory() as directory:
        result=subprocess.run([sys.executable,str(ROOT/'tools/firmware/build_release.py'),
                               '--usb-mode-switch','--out',directory],env=env,text=True,capture_output=True)
        assert result.returncode==0,result.stdout+result.stderr
        out=Path(directory)/report['version']
        assert (out/'L6.BIN').read_bytes()==image
        assert recipes.rebuild(SOURCE.read_bytes(),json.loads((out/'recipe.json').read_text()))==image
        summary=json.loads(result.stdout.strip().splitlines()[-1])
        assert not summary['pinned']
    assert {p.name:p.read_bytes() for p in shelf.iterdir() if p.is_file()}==published
    print(json.dumps(dict(passed=True,groups=7,sha256=digest(image),device_access=False,
                          checks=['original reset and scatter','native worker requests and stereo descriptors',
                                  'stereo MASTER and multichannel audio in both formats, wrap and pending changes',
                                  'panel holds, recording refusals, save requests and LED restoration',
                                  'playback and recorder isolation','recipe reconstruction',
                                  'separate CLI output and unchanged hosted patcher'])))


if __name__=='__main__':
    if not __debug__:sys.exit('Verification requires assertions enabled')
    main()
