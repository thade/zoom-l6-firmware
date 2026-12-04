#!/usr/bin/env python3
"""Write the v1.10 -> v1.20 address map the tools and emulation suites use
(tools/firmware/stock_v120_map.json). Needs both stock images; read-only.

The map holds addresses only, no stock bytes. Each v1.10 address the release
path names (the Python tools, the emulation suites the release checks import,
the release C sources) gets its v1.20 address and how it was found:

- code: the instruction streams of both images are aligned. Instruction
  windows that occur once in each image (branch targets, movw/movt
  immediates and PC-relative offsets masked) are anchors; between two
  anchors with the same instruction count the instructions correspond one to
  one. An address inside the code region that is not an instruction takes
  the shift of the aligned instructions on both sides, which must agree.
- DSP code (0x2022xxxx) and its source in the image: the byte-level match of
  the two DSP records.
- image layout: the scatter table, the record sources and the added-code
  span, from the two scatter tables.
- data (SDRAM, DTCM): every constant the aligned code loads (literal or
  movw/movt) pairs a v1.10 address with its v1.20 one. An address takes the
  shift of the nearest pairs below and above it, which must agree, or is a
  pair itself.
- free: not stock, unused in both images (research fixtures place code and
  test data there); unchanged.

Anything else is left out, and stock_target.S() refuses it under v1.20, so a suite
that needs it fails instead of running against the wrong address.
"""
import bisect,collections,difflib,hashlib,json,re,struct,sys
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).with_name('stock_v120_map.json')
BIAS=0x80000e00
OLD=dict(path='Reference/L6_v1.10_E/L6.BIN',sha='64f1f36b8383176b5d841911fbf3c16205139a313ee88be906f313b1a98a33fb',table=0x800a68dc,table_end=0x800a695c)
NEW=dict(path='Reference/L6_v1.20_E/L6.BIN',sha='0517813eca54f29f6bb70d2010d9b34642c16613bea3e7c8c9e6d73bf1c5ba60',table=0x800a7fc0,table_end=0x800a8040)
DSP=0x20220000
BRANCH=re.compile(r'^(b|bl|blx|b\.w|bl\.w|cbz|cbnz|b[a-z]{2}(\.w)?)$')
# Files whose address literals are mapped: the release C sources, and the
# module closure of the release checks (computed from their imports).
ROOTS=('tests/emulation/verify_master_ref.py','tests/emulation/verify_stereo_aux_hooks.py','tests/emulation/verify_long_uptime.py',
       'tests/emulation/verify_usb_reorder.py','tests/emulation/verify_usb_reorder_release.py',
       'tests/emulation/verify_usb_mode_switch.py','tests/emulation/verify_usb_auto_stereo.py',
       'tests/emulation/verify_master_everyday.py','tests/emulation/verify_patcher.py','tests/emulation/verify_aux_limiter.py',
       'tools/firmware/build_release.py','tools/firmware/verify_release.py','tools/firmware/build_master_trial.py')
SOURCES=('src/capture/master','src/capture/hook_macros.inc','src/diagnostics/health_hooks.S','tests/fixtures/capture_source_reuse.ld')
LITERAL=re.compile(r'0x(?:80|20)[0-9a-fA-F]{6}')

def norm(m,op):
    if BRANCH.match(m):op=re.sub(r'#0x[0-9a-f]+','#T',op)
    elif m in('movw','movt'):op=re.sub(r'#(0x[0-9a-f]+|\d+)','#I',op)
    elif 'pc' in op or m=='adr':op=re.sub(r'#(-?0x[0-9a-f]+|-?\d+)','#P',op)
    return m+' '+op

class Image:
    def __init__(self,spec):
        self.data=(ROOT/spec['path']).read_bytes();self.spec=spec
        if hashlib.sha256(self.data).hexdigest()!=spec['sha']:raise SystemExit(f"{spec['path']}: not the expected stock image")
        self.records=[struct.unpack_from('<4I',self.data,a-BIAS) for a in range(spec['table'],spec['table_end'],16)]
        self.main_end=0x80001000+struct.unpack_from('<I',self.data,0x2851f8)[0]
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);md.skipdata=True
        self.ins=list(md.disasm_lite(self.data[0x600:spec['table']-BIAS],BIAS+0x600))
        self.addr=[i[0] for i in self.ins];self.index={a:n for n,a in enumerate(self.addr)}
        self.tokens=[norm(m,o) for _,_,m,o in self.ins]
    def word(self,a):return struct.unpack_from('<I',self.data,a-BIAS)[0]
    def const(self,n):
        a,_,m,o=self.ins[n]
        lit=re.match(r'(\w+), \[pc, #(0x[0-9a-f]+|\d+)\]',o)
        if m.startswith('ldr') and lit:
            p=((a+4)&~3)+int(lit[2],0)
            if 0x80001000<=p<self.spec['table']:return self.word(p)
        if m=='movw':
            reg,lo=o.split(', #')
            for k in range(n+1,min(n+8,len(self.ins))):
                if self.ins[k][2]=='movt' and self.ins[k][3].startswith(reg+','):
                    return int(self.ins[k][3].split('#')[1],0)<<16|int(lo,0)
        return None
    def dsp(self):
        source,dest,length,_=next(r for r in self.records if r[1]==DSP)
        return source,self.data[source-BIAS:source-BIAS+length]

def align(old,new,k=8):
    """Instruction index map old -> new."""
    count=lambda t:collections.Counter(tuple(t[n:n+k]) for n in range(len(t)-k))
    co,cn=count(old.tokens),count(new.tokens)
    where={tuple(new.tokens[n:n+k]):n for n in range(len(new.tokens)-k) if cn[tuple(new.tokens[n:n+k])]==1}
    pairs=[(n,where[g]) for n in range(len(old.tokens)-k) if co[g:=tuple(old.tokens[n:n+k])]==1 and g in where]
    # Longest chain increasing in both images.
    tails=[];prev=[None]*len(pairs);ends=[]
    for i,(_,b) in enumerate(pairs):
        j=bisect.bisect_left(tails,b)
        if j==len(tails):tails.append(b);ends.append(i)
        else:tails[j]=b;ends[j]=i
        prev[i]=ends[j-1] if j else None
    chain=[];i=ends[-1]
    while i is not None:chain.append(pairs[i]);i=prev[i]
    chain.reverse()
    mapping={}
    for (a1,b1),(a2,b2) in zip(chain,chain[1:]+[chain[-1]]):
        mapping[a1]=b1
        if a2-a1==b2-b1 and all(old.tokens[a1+d]==new.tokens[b1+d] for d in range(a2-a1)):
            for d in range(1,a2-a1):mapping[a1+d]=b1+d
    return mapping

def build_map(old,new):
    imap=align(old,new)
    # Code addresses: aligned instructions, and their shifts for the gaps.
    code={old.addr[a]:new.addr[b] for a,b in imap.items()}
    code_keys=sorted(code)
    # DSP bytes.
    (so,do),(sn,dn)=old.dsp(),new.dsp()
    blocks=[b for b in difflib.SequenceMatcher(None,do,dn,autojunk=False).get_matching_blocks() if b.size]
    # Data: constants the aligned code loads.
    pairs=collections.defaultdict(collections.Counter)
    for a,b in imap.items():
        c,c2=old.const(a),new.const(b)
        # A movw/movt pair whose low half stayed while the high half moved is an
        # offset loaded next to an unrelated movt, not an address.
        if c is None or c2 is None or (c!=c2 and (c-c2)&0xffff==0 and old.ins[a][2]=='movw'):continue
        pairs[c][c2]+=1
    data={c:v.most_common(1)[0][0] for c,v in pairs.items() if len(v)==1 or v.most_common(1)[0][1]>sum(v.values())//2}
    data_keys=sorted(data)
    ro,rn=old.records,new.records

    def via_shift(keys,table,x,limit):
        i=bisect.bisect_right(keys,x)
        lo=keys[i-1] if i else None;hi=keys[i] if i<len(keys) else None
        if lo==x:return table[x],'exact'
        if lo is None or hi is None or x-lo>limit or hi-x>limit:return None,None
        d1,d2=table[lo]-lo,table[hi]-hi
        return (x+d1,f'between {lo:#x} and {hi:#x}') if d1==d2 else (None,f'shifts differ around it ({d1:+#x}, {d2:+#x})')

    def dsp_offset(k):
        for b in blocks:
            if b.a<=k<b.a+b.size:return b.b+k-b.a
        return None

    def translate(x):
        if DSP<=x<DSP+len(do):
            k=dsp_offset(x-DSP);return (None,'DSP bytes changed') if k is None else (DSP+k,'DSP')
        if so<=x<so+len(do):
            k=dsp_offset(x-so);return (None,'DSP bytes changed') if k is None else (sn+k,'DSP source')
        if old.spec['table']<=x<old.spec['table_end']+0x24:return x-old.spec['table']+new.spec['table'],'scatter table'
        copy=ro[[r[1] for r in ro].index(DSP)][3]   # the plain copy helper (the DSP record's)
        for r_old,r_new in zip(ro,rn):    # record sources inside the image
            if not r_old[0] or r_old[0]==so or r_old[0]>=old.main_end or r_old[2]!=r_new[2]:continue
            if x==r_old[0]:return r_new[0],'record source'
            # Inside a record only a plain copy keeps offsets (a compressed
            # record's length is its output's), and only within MAIN.
            if r_old[3]==copy and r_old[0]<x<min(r_old[0]+r_old[2],old.main_end):return x-r_old[0]+r_new[0],'record source'
        if 0x80001000<=x<old.spec['table']:
            m,how=via_shift(code_keys,code,x,0x400)
            return m,how and 'code '+how
        if old.main_end<=x<old.main_end+0x40:return x-old.main_end+new.main_end,'image end'
        free=free_in_both(x)
        if free:return x,'free in both images'
        m,how=via_shift(data_keys,data,x,0x4000)
        return m,how and 'data '+how

    def used(img,x):
        if 0x80001000<=x<img.main_end:return True
        return any(d<=x<d+n for _,d,n,_ in img.records if d)
    def free_in_both(x):
        return 0x80000000<=x<0x82000000 and not used(old,x) and not used(new,x)
    return translate

def literals():
    files=set();stack=[ROOT/r for r in ROOTS]
    def find(mod):
        for d in('tests/emulation','tools/firmware','tools/device'):
            if (p:=ROOT/d/(mod+'.py')).exists():return p
    while stack:
        f=stack.pop()
        if f in files or not f.exists():continue
        files.add(f)
        for m in re.findall(r'^\s*(?:from\s+(\w+)\s+import|import\s+([\w, ]+))',f.read_text(),re.M):
            for name in([m[0]] if m[0] else [x.strip().split(' as ')[0] for x in m[1].split(',')]):
                if (p:=find(name)) and p not in files:stack.append(p)
    for s in SOURCES:
        p=ROOT/s;files|=set(p.glob('*.[chS]')) if p.is_dir() else {p}
    # The version table and the map's own tools hold v1.20 addresses; the
    # sources write each address AT(v1.10, v1.20). Only v1.10 values are keys.
    files-={ROOT/'tools/firmware'/n for n in ('stock_target.py','stock_map.py','map_stock_versions.py')}
    files-={ROOT/'src/capture/master/stock_target.h',ROOT/'tests/fixtures/capture_source_reuse_v120.ld'}
    found={}
    for f in sorted(files):
        text=re.sub(r'AT\(\s*(0x[0-9a-fA-F]+u?)\s*,\s*0x[0-9a-fA-F]+u?\s*\)',r'\1',f.read_text())
        for x in LITERAL.findall(text):
            v=int(x,16)
            if 0x80001000<=v<0x82000000 or 0x20000000<=v<0x20240000:found.setdefault(v,set()).add(str(f.relative_to(ROOT)))
    return found,sorted(str(f.relative_to(ROOT)) for f in files)

def main():
    old,new=Image(OLD),Image(NEW);translate=build_map(old,new)
    found,files=literals();entries={};missing=[]
    for v in sorted(found):
        m,how=translate(v)
        if m is None:missing.append(dict(address=f'{v:#010x}',why=how or 'no nearby reference',used_in=sorted(found[v])))
        else:entries[f'{v:#010x}']=[f'{m:#010x}',how]
    OUT.write_text(json.dumps(dict(note='v1.10 address -> [v1.20 address, how found]; written by tools/firmware/stock_map.py, '
                                   'reviewed entries in stock_target.py MANUAL override this file',
                                   old_sha256=OLD['sha'],new_sha256=NEW['sha'],files=files,map=entries,unmapped=missing),indent=1)+'\n')
    print(json.dumps(dict(mapped=len(entries),unmapped=len(missing),out=str(OUT.relative_to(ROOT)))))
    for e in missing:print(e['address'],e['why'],' '.join(e['used_in'])[:150],file=sys.stderr)

if __name__=='__main__':main()
