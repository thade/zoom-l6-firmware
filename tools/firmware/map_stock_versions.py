#!/usr/bin/env python3
"""Map the release's stock v1.10 addresses to Zoom's L6 v1.20. Read-only.

Code addresses are matched by the normalized instruction window around them
(branch targets, movw/movt immediates and PC-relative offsets masked), which
must match exactly once in v1.20. Data addresses are matched through the code
that loads them: each constant near the address (literal pool, or movw/movt
pair) is followed to its v1.20 instruction and the loaded constants vote on
the shift. Addresses reached only as CONFIG+offset (VIEW, PENDING, the switch
bytes) follow CONFIG; see docs/research/firmware_v120_findings.txt.

Needs Reference/L6_v1.10_E/L6.BIN and Reference/L6_v1.20_E/L6.BIN, and
capstone (the research environment). Prints one line per address.
"""
import collections,hashlib,re,struct,subprocess
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS

ROOT=Path(__file__).resolve().parents[2]
BIAS=0x80000e00
STOCK={'1.10':('Reference/L6_v1.10_E/L6.BIN','64f1f36b8383176b5d841911fbf3c16205139a313ee88be906f313b1a98a33fb',0x800a691c),
       '1.20':('Reference/L6_v1.20_E/L6.BIN','0517813eca54f29f6bb70d2010d9b34642c16613bea3e7c8c9e6d73bf1c5ba60',0x800a8000)}
# Patch sites and continuations named only in the planners, not in src/.
PLANNER_SITES=(0x80067a84,0x800745e8,0x800745b8,0x8002c258,0x8002c39c,0x8002c3d4,0x8002c408,0x8002c440,
               0x80020690,0x8001aee8,0x80018316,0x80001994,0x800794a8)
# Fields the code reaches only as base+offset (the offsets are unchanged in
# v1.20): they follow their base.
BASED={0x804430d8:0x80440dc8,   # VIEW = CONFIG+0x2310
       0x8044337f:0x80440dc8,   # PENDING = CONFIG+0x25b7
       0x20015e4c:0x20010a48}   # ACTIVE = renderer table+0x5404 (0x80018190)
BRANCH=re.compile(r'^(b|bl|blx|b\.w|bl\.w|cbz|cbnz|b[a-z]{2}(\.w)?)$')

def norm(mnemonic,op):
    if BRANCH.match(mnemonic):op=re.sub(r'#0x[0-9a-f]+','#T',op)
    elif mnemonic in('movw','movt'):op=re.sub(r'#(0x[0-9a-f]+|\d+)','#I',op)
    elif 'pc' in op or mnemonic=='adr':op=re.sub(r'#(-?0x[0-9a-f]+|-?\d+)','#P',op)
    return mnemonic+' '+op

class Image:
    def __init__(self,version):
        path,sha,self.table=STOCK[version];self.data=(ROOT/path).read_bytes()
        if hashlib.sha256(self.data).hexdigest()!=sha:raise SystemExit(f'{path} is not stock L6 v{version}')
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);md.skipdata=True
        self.ins=list(md.disasm_lite(self.data[0x600:self.table-BIAS],BIAS+0x600))
        self.addr=[i[0] for i in self.ins];self.index={a:n for n,a in enumerate(self.addr)}
        self.tokens=[norm(m,o) for _,_,m,o in self.ins]
        self.grams=collections.defaultdict(list)
        for n in range(len(self.tokens)-8):self.grams[tuple(self.tokens[n:n+8])].append(n)
    def word(self,a):return struct.unpack_from('<I',self.data,a-BIAS)[0]
    def const(self,n):
        """The constant instruction n loads: a literal, or movw plus the movt of the same register."""
        a,_,m,o=self.ins[n]
        lit=re.match(r'(\w+), \[pc, #(0x[0-9a-f]+|\d+)\]',o)
        if m.startswith('ldr') and lit:
            p=((a+4)&~3)+int(lit[2],0)
            if 0x80001000<=p<self.table:return self.word(p)
        if m=='movw':
            reg,lo=o.split(', #')
            for k in range(n+1,min(n+8,len(self.ins))):
                if self.ins[k][2]=='movt' and self.ins[k][3].startswith(reg+','):
                    return int(self.ins[k][3].split('#')[1],0)<<16|int(lo,0)
        return None

def match(old,new,n,before=12):
    """Index in new of old's instruction n, or None: the shortest window that matches once."""
    best=None
    for d in range(before+1):
        start=n-d
        if start<0:continue
        hits=new.grams.get(tuple(old.tokens[start:start+8]),[])
        for length in(8,12,16,24,32,48):
            hits=[j for j in hits if new.tokens[j:j+length]==old.tokens[start:start+length]]
            if len(hits)<=1:break
        if len(hits)==1 and (best is None or length<best[0]):best=(length,hits[0]+d)
        if best and best[0]<=12:break
    return best and best[1]

def map_code(old,new,a):
    if a&~1 not in old.index:return None,'not an instruction boundary'
    j=match(old,new,old.index[a&~1])
    return (None,'no unique match') if j is None else (new.addr[j]|a&1,'code window')

def map_data(old,new,refs,v,span=0x2000):
    votes=collections.Counter()
    for c in sorted((c for c in refs if c<=v<c+span),key=lambda c:v-c)[:6]:
        for n in refs[c][:12]:
            j=match(old,new,n)
            c2=None if j is None else new.const(j)
            if c2 is not None:votes[c2-c]+=1
    if not votes:return None,'no reference in code'
    (delta,count),*others=votes.most_common();total=sum(votes.values())
    note=f'shift {delta:+#x} ({count}/{total} references)'
    return v+delta,note+('' if count==total else ', others '+', '.join(f'{d:+#x}' for d,_ in others[:3]))

def release_addresses():
    # The sources write each address AT(v1.10, v1.20); only the v1.10 value is
    # mapped. Code for v1.20 alone (#if L6_STOCK==120) has no v1.10 address.
    files=[*sorted(set((ROOT/'src/capture/master').glob('*.[chS]'))-{ROOT/'src/capture/master/stock_target.h'}),
           ROOT/'tests/fixtures/capture_source_reuse.ld']
    text=lambda f:re.sub(r'AT\(\s*(0x[0-9a-fA-F]+u?)\s*,\s*0x[0-9a-fA-F]+u?\s*\)',r'\1',
                         re.sub(r'#if L6_STOCK==120\n.*?#(else|endif)','',f.read_text(),flags=re.S))
    found={int(x,16) for f in files for x in re.findall(r'0x(?:80|20)[0-9a-fA-F]{6}',text(f))}
    return sorted(found|set(PLANNER_SITES))

def main():
    old,new=Image('1.10'),Image('1.20')
    refs=collections.defaultdict(list)
    for n in range(len(old.ins)):
        c=old.const(n)
        if c is not None and (0x20000000<=c<0x20030000 or 0x80000000<=c<0x82000000):refs[c].append(n)
    for v in release_addresses():
        if v in BASED:
            base,_=map_data(old,new,refs,BASED[v]);kind='data'
            m,how=base and base+v-BASED[v],f'{BASED[v]:#010x}{v-BASED[v]:+#x}'
        elif 0x80001000<=v<old.table:kind,(m,how)='code',map_code(old,new,v)
        elif v<0x800b8000 and v>=0x80000000:kind,m,how='image',None,'image layout: see the findings'
        else:kind,(m,how)='data',map_data(old,new,refs,v)
        print(f'{v:#010x}  {kind:5}  {m:#010x}  {how}' if m is not None else f'{v:#010x}  {kind:5}  ----------  {how}')

if __name__=='__main__':main()
