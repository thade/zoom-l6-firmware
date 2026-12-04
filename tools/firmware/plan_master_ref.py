#!/usr/bin/env python3
"""Byte-checked patch plan for the master reference. JSON only, no image.

Sites: the two startup sites, recorder admission and the stop cursor setter,
the five Main receive calls and, in the trial, the Editor query parser. The
stock ring size stays stock. DSP edits are the two AUX limiter detector call
sites in builds with AUX_LINK (LINK_SPECS), plus twelve USB source selections
when usb_inputs_first is requested. The DSP
record is repacked so the code can reuse its consumed source span.
"""
from stock_target import S,TARGET,VERSION
import hashlib,json,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS
from build_deployment_probe import SOURCE,STOCK_SHA,validate
from capture_jump_patches import ROOT,BIAS,SCATTER,symbols
from capture_source_reuse_layout import CODE_INTERVAL
from plan_capture_hooks import make_patch as main_patch
from plan_capture_startup import SPECS as STARTUP_SPECS,make_patch as startup_patch
from plan_capture_transitions import RECEIVERS,receive_patch
from plan_capture_packing import report as packing_report
from plan_simple_capture import QUERY_SPEC,reuse_packing,interior_branches
from build_usb_reorder import dsp_patches as usb_patches

ELF=ROOT/'src/capture/master/master-ref.elf'
TRIAL_ELF=ROOT/'src/capture/master/master-ref-trial.elf'
RECORDER_SPECS=(
    dict(site=S(0x8000b158),original='40f20120',adapter='mr_admit_hook',resume=S(0x8000b15c),
         replay='movw r0,#0x201',purpose='stock recorder admitted its seven streams'),
    dict(site=S(0x80006918),original=TARGET['stop_cursor'],adapter='mr_stop_hook',resume=S(0x8000691c),
         replay=f"movw r2,#{TARGET['config_low']:#x}",purpose='stock stop cursor setter; RecStop notes the take folder'))
# Stereo AUX: the gain-ramp request entry (pass-through replays the prologue)
# and the apply veneers of mono pan and stereo balance (replaced outright).
STEREO_SPECS=(
    dict(site=S(0x80010398),original='10b584b0',adapter='sa_ramp',resume=S(0x8001039c),
         replay='push {r4,lr}; sub sp,#16 (in sa_ramp_original)',purpose='stereo AUX: AUX1 requests drive both sides'),
    dict(site=S(0x80002ac0),original=TARGET['mono_pan_veneer'],adapter='sa_mono_pan',resume=S(0x80002ac6),
         replay='none: veneer replaced',purpose='stereo AUX: mono pan also refreshes the pair'),
    dict(site=S(0x800028d8),original='032888bf',adapter='sa_balance',resume=S(0x800028dc),
         replay='none: veneer replaced',purpose='stereo AUX: stereo balance also refreshes the pair'),
    dict(site=S(0x80002b78),original='46f66871',adapter='sa_reset1',resume=S(0x80002b7c),
         replay='none: veneer replaced',purpose='stereo AUX: Editor mixer reset 1, then the bulk recompute'),
    dict(site=S(0x80002b90),original='46f66871',adapter='sa_reset2',resume=S(0x80002b94),
         replay='none: veneer replaced',purpose='stereo AUX: Editor mixer reset 2, then the bulk recompute'))
PLAY_SPEC=dict(site=S(0x80018316),original='10b50446',adapter='mr_play_hook',resume=S(0x8001831a),
               replay='push {r4,lr}; mov r4,r0',purpose='stock pad start (every trigger, on Main): take history')
# Linked AUX limiters (builds with AUX_LINK): the two AUX output limiters'
# per-sample detectors in the copied audio code read the louder of both sides
# in stereo. Each site's three instructions (vldr s0,[r5]; bl fabsf veneer;
# vcmp.f32 s0,s16) become movw/movt r0 with the routine's address, blx r0 and
# a nop; the routine does all three. See docs/research/aux_limiter_link_findings.txt.
LINK_SPECS=(
    dict(site=S(0x20227c6a),original='95ed000a05f0e4fcb4ee480a',adapter='sa_limit_a',resume=S(0x20227c76),
         replay='vldr s0,[r5]; fabsf; vcmp.f32 s0,s16 (in the routine)',purpose='AUX 1 limiter detector: the louder side in stereo'),
    dict(site=S(0x20227eee),original='95ed000a05f0a2fbb4ee480a',adapter='sa_limit_b',resume=S(0x20227efa),
         replay='vldr s0,[r5]; fabsf; vcmp.f32 s0,s16 (in the routine)',purpose='AUX 2 limiter detector: the louder side in stereo'))
USB_CALLS=(
    (S(0x8001079c),'2af070fd' if VERSION=='1.10' else '2bf028fe',S(0x8003b280),'usb_capture'),
    (S(0x80046b06),'f4f74ffd' if VERSION=='1.10' else 'f4f75bfd',S(0x8003b5a8),'usb_start'),
    (S(0x80046ca2),'f4f781fc' if VERSION=='1.10' else 'f4f78dfc',S(0x8003b5a8),'usb_start'))

def mov16(imm16,top=False,rd=0):
    """MOVW (or MOVT) rd,#imm16, encoding T3."""
    i=(imm16>>11)&1;imm4=imm16>>12;imm3=(imm16>>8)&7;imm8=imm16&255
    return struct.pack('<2H',(0xf2c0 if top else 0xf240)|i<<10|imm4,imm3<<12|rd<<8|imm8)

def link_patch(stock,spec,target):
    """A DSP-code call site: movw/movt r0,target; blx r0; nop. Byte-checked."""
    if not target&1 or not CODE_INTERVAL[0]<=target<CODE_INTERVAL[1]:raise ValueError('target must be Thumb code in the code interval')
    site=spec['site'];old=bytes.fromhex(spec['original']);offset=SCATTER[0]-BIAS+site-SCATTER[1]
    if stock[offset:offset+len(old)]!=old:raise ValueError('stock DSP instruction bytes differ')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);decoded=list(md.disasm(old,site))
    if sum(i.size for i in decoded)!=len(old) or site+len(old)!=spec['resume']:raise ValueError('patch must cover complete instructions')
    patch=mov16(target&0xffff)+mov16(target>>16,top=True)+b'\x80\x47'+b'\x00\xbf'
    if len(patch)!=len(old):raise ValueError('patch span')
    new=[f'{i.mnemonic} {i.op_str}'.strip() for i in md.disasm(patch,site)]
    if new!=[f'movw r0, #{target&0xffff:#x}',f'movt r0, #{target>>16:#x}','blx r0','nop']:raise ValueError(f'unexpected encoding {new}')
    return dict(**spec,source_file_offset=offset,bytes=len(old),target=target,patch=patch.hex(),
                decoded_original=[f'{i.mnemonic} {i.op_str}' for i in decoded])

def plan(elf_path=None,trial=False,usb_inputs_first=False):
    elf_path=elf_path or (TRIAL_ELF if trial else ELF)
    stock=SOURCE.read_bytes()
    if hashlib.sha256(stock).hexdigest()!=STOCK_SHA:raise ValueError('unsupported stock firmware')
    validate(stock);names=symbols(elf_path)
    if 'usb_start' in names and not usb_inputs_first:
        raise ValueError('the USB mode switch requires inputs-first DSP packing')
    if any(n in names for n in ('placement_tap_hook','placement_commit_hook','sc_ring_frames')):
        raise ValueError('master reference builds must not tap the DSP audio or resize the ring')
    # Apply source selections before compression, alongside the linked limiters.
    dsp_patches=[link_patch(stock,s,names[s['adapter']]) for s in LINK_SPECS] if 'sa_limit_a' in names else []
    if usb_inputs_first:dsp_patches+=usb_patches(stock)
    p=reuse_packing(elf_path,dsp=False,dsp_patches=dsp_patches);p['names']=names;at=dict(code_interval=CODE_INTERVAL)
    patches=[startup_patch(stock,s,names[s['adapter']],**at) for s in STARTUP_SPECS]
    if trial:patches.append(main_patch(stock,QUERY_SPEC,names['health_parser'],**at))
    patches+=[main_patch(stock,s,names[s['adapter']],**at) for s in RECORDER_SPECS]
    if 'mr_play_hook' in names:patches.append(main_patch(stock,PLAY_SPEC,names['mr_play_hook'],**at))
    if 'sa_ramp' in names:patches+=[main_patch(stock,s,names[s['adapter']],**at) for s in STEREO_SPECS]
    patches+=[receive_patch(stock,site,old,names['mr_main_receive'],adapter='mr_main_receive',**at)
              for site,old in RECEIVERS]
    if 'usb_start' in names:
        patches+=[receive_patch(stock,site,old,names[adapter],original_callee=callee,adapter=adapter,**at)
                  for site,old,callee,adapter in USB_CALLS]
    ordered=sorted(patches,key=lambda x:x['site'])
    for a,b in zip(ordered,ordered[1:]):
        if a['site']+len(bytes.fromhex(a['patch']))>b['site']:raise ValueError('MAIN patches overlap')
    # Replayed instructions are re-executed at a new address: none may read PC.
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);md.detail=True
    for q in patches:
        if q['adapter'].startswith('startup_') or q['adapter']=='mr_main_receive':continue
        for i in md.disasm(bytes.fromhex(q['original']),q['site']):
            if 'pc' in i.op_str:raise ValueError(f"displaced PC-relative instruction at {q['site']:#x}")
    interiors=interior_branches(stock,patches+dsp_patches)
    if interiors:raise ValueError('direct branch enters a displaced span: '+str(interiors))
    pack=packing_report(p)
    return dict(status='offline_master_ref_trial_plan' if trial else 'offline_master_ref_plan_not_deployable',
        firmware_sha256=STOCK_SHA,pack=p,elf_sha256=hashlib.sha256(elf_path.read_bytes()).hexdigest(),
        patches=ordered,DSP_patches=dsp_patches,packing=pack,code_bytes=len(p['code']),
        globals_bytes=p['jumps']['globals_end']-p['jumps']['globals_start'],patch_sites=len(patches),
        limitations=['JSON only; no container, checksum, staging or installation',
            'Code/globals reuse the consumed DSP source span executed from in experiment 16',
            'Pad playback of a stock master in place is unproven on hardware',
            'Linear direct-branch scan cannot exclude indirect entries into displaced spans'])

def main():
    r=plan();r.pop('pack');out=ROOT/'analysis/master_ref_plan.json';out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(dict(patch_sites=r['patch_sites'],code_bytes=r['code_bytes'],
        globals_bytes=r['globals_bytes'],spare_bytes=r['packing']['spare_bytes'],report=str(out))))
if __name__=='__main__':main()
