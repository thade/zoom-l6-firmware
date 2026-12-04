#!/usr/bin/env python3
"""Verify the stock-only automatic stereo/multichannel patch without a compiler."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
from unittest.mock import patch as replace

import build_usb_reorder as builder
from verify_pad_protocol import IMAGE, ROOT
from verify_usb_memory_providers import (
    initialized, select, construct, PROFILES, PIDS, worker_request,
)
from verify_usb_ring_bounds import metadata_cases
from verify_usb_reorder import marker_pack, transmit, playback, full_dsp, permute
from stock_target import S, MAIN_END, VERSION


def main():
    image,edits=builder.patch(IMAGE,auto_stereo=True)
    original,_=builder.patch(IMAGE)
    if VERSION=='1.10':
        assert builder.digest(original)=='06d188db803e738dece04b0bf73f0e921c9fab95c9f460971d4f62f14bdfef9b'
    assert image!=original and len(image)==len(IMAGE)
    allowed=set(range(builder.CHECKSUM_OFFSET,builder.CHECKSUM_OFFSET+4))
    for edit in edits:
        offset=int(edit['file_offset'],16)
        allowed.update(range(offset,offset+len(bytes.fromhex(edit['after']))))
    assert {i for i,(a,b) in enumerate(zip(IMAGE,image)) if a!=b}<=allowed
    assert len(edits)==15
    rows=['original reorder preserved; only twelve DSP and three MAIN spans plus checksum may change']

    def prepare(m):
        m.uc.mem_write(S(0x80001000),image[0x200:MAIN_END])

    for selector,expected in enumerate((0x89f,0x88f,0x89f,0x88f,0x89d,0x88d),5):
        _,before=worker_request(selector)
        _,after=worker_request(selector,prepare)
        assert struct.unpack_from('<H',after,4)[0]==expected
        assert before[:4]+before[6:]==after[:4]+after[6:]
        for flag in (0,1):
            m=initialized()
            select(m,PROFILES[PIDS.index(expected)],flag)
            formats=metadata_cases(m)
            assert {b[1] for rate,a,b in formats}==({2,12} if expected in (0x88f,0x89f) else {2})
            assert {rate for rate,a,b in formats}=={48000}
            construct(m,0,False)
    rows.append('all six native worker requests and stereo/multichannel descriptor construction')

    stock,_,_=marker_pack(IMAGE)
    changed,_,_=marker_pack(image)
    for floating in (False,True):
        for cursor in (0,64,96,127):
            for frames in (0,1,2,3,4,5,63,64):
                old=transmit(stock,floating,cursor,frames=frames)
                expected=b''.join(old[f*48:f*48+8] for f in range(frames))
                assert transmit(changed,floating,cursor,channels=2,frames=frames)==expected
                assert transmit(changed,floating,cursor,frames=frames)==permute(
                    old+bytes((64-frames)*48))[:frames*48]
            for channels in (2,12):
                assert transmit(changed,floating,cursor,False,channels=channels) is None
        rows.append(f'{"float32" if floating else "PCM24"} stereo MASTER and inputs-first multichannel, tails, wrap and inactive USB')
        for cursor in (0,96):
            assert playback(image,floating,cursor)==playback(IMAGE,floating,cursor)
    rows.append('four-channel playback remains stock in both formats')

    for before,after in zip(full_dsp(IMAGE),full_dsp(image)):
        assert after[0]==permute(before[0]) and any(before[0])
        assert after[1:]==before[1:]
    rows.append('original DSP copy loader, recorder buffers and physical-output isolation')
    for candidate in (original,image):
        for auto in (False,True):
            try:
                builder.patch(candidate,auto_stereo=auto)
            except ValueError:
                pass
            else:
                raise AssertionError('Modified firmware accepted')
    with tempfile.TemporaryDirectory(dir=ROOT/'analysis') as directory:
        out=Path(directory)/'usb_reorder'
        with replace.object(builder,'OUT',out),redirect_stdout(io.StringIO()):
            builder.build()
            builder.build(auto_stereo=True)
        auto=out.with_name(out.name.replace('usb_reorder','usb_reorder_auto_stereo',1))
        assert (out/'L6.BIN').read_bytes()==original
        assert (auto/'L6.BIN').read_bytes()==image
        assert (auto/'SHA256SUMS').read_text()==f'{builder.digest(image)}  L6.BIN\n'
        report=json.loads((auto/'manifest.json').read_text())
        assert report['auto_stereo'] and not report['fallback_hold']
        assert report['edits']==edits and report['sha256']==builder.digest(image)
    rows.append('separate persisted builds, manifest, checksum and already-patched rejection')
    report=dict(passed=True,groups=len(rows),checks=rows,stock_version=VERSION,sha256=builder.digest(image),device_access=False,
                limitations=['Host enumeration, flash update and hardware timing are not emulated',
                             'Only the v1.10 combined automatic build was hardware-tested'])
    (ROOT/'analysis/usb_auto_stereo_verification.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__=='__main__':
    if not __debug__:sys.exit('Verification requires assertions enabled')
    main()
