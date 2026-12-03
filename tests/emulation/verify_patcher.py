#!/usr/bin/env python3
"""The browser patcher's own JavaScript run under Node. patcher/patcher.js
rebuilds each committed current recipe (one per stock version, from
patcher/recipes/index.json) from the stock file it names, when that file is
in Reference/, and the release made from v1.20 from the current build; it
refuses any other input and refuses a damaged recipe by its output hash.
choose() picks the recipe by the dropped file's stock hash, as the page does.
patcher/mixer.js (send to the mixer) against a modelled L6 Editor port and
card folders (patcher_mixer.mjs), and zip.js on zips of the stock file. Not
covered: real Web MIDI and folder access, and the page's own DOM code.
Skipped without Node, and under L6_STOCK=1.10 (its release is 0.4.0, made
from v1.20). No device access.
"""
import hashlib,json,shutil,subprocess,sys,tempfile
from pathlib import Path
import stock_target
ROOT=Path(__file__).resolve().parents[2]
STOCK=stock_target.SOURCE
SCRIPT='''
import { readFileSync } from 'node:fs';
import { build, choose, stockVersion } from %s;
const [stockPath, recipePath, ...others] = process.argv.slice(2);
const stock = new Uint8Array(readFileSync(stockPath));
const recipe = JSON.parse(readFileSync(recipePath, 'utf8'));
const offered = [recipe, ...others.map((p) => JSON.parse(readFileSync(p, 'utf8')))];
const out = {};
const ok = await build(stock, recipe); out.hash = ok.hash; out.bytes = ok.image.length; out.stock = ok.stockHash;
out.chosen = choose(offered, ok.stockHash)?.version ?? null; out.stock_version = stockVersion(recipe);
out.none = choose(offered, '0'.repeat(64));
const wrong = Uint8Array.from(stock); wrong[0x300] ^= 1;
try { await build(wrong, recipe); out.wrong = 'built'; } catch (e) { out.wrong = e.kind; }
const damaged = structuredClone(recipe); const code = damaged.span.code;
damaged.span.code = (code.startsWith('AAAA') ? 'BBBB' : 'AAAA') + code.slice(4);   // valid base64, wrong bytes
try { await build(stock, damaged); out.damaged = 'built'; } catch (e) { out.damaged = e.kind; }
try { await build(stock.subarray(0, 1000), recipe); out.short = 'built'; } catch (e) { out.short = e.kind; }
console.log(JSON.stringify(out));
'''

def node_build(node,stock,recipe_path,*others):
    with tempfile.TemporaryDirectory() as tmp:
        script=Path(tmp)/'run.mjs';script.write_text(SCRIPT%json.dumps((ROOT/'patcher/patcher.js').as_uri()))
        r=subprocess.run([node,str(script),str(stock),str(recipe_path),*map(str,others)],capture_output=True,text=True)
    if r.returncode:sys.exit(r.stdout+r.stderr)
    out=json.loads(r.stdout)
    assert (out['wrong'],out['damaged'],out['short'],out['none'])==('stock','result','stock',None),out
    return out

def main():
    node=shutil.which('node')
    if not node:print(json.dumps(dict(passed=True,groups=0,skipped='no node'))) ;return
    if stock_target.VERSION!='1.20':print(json.dumps(dict(passed=True,groups=0,skipped='needs L6_STOCK=1.20')));return
    cases=[]
    shelf=ROOT/'patcher/recipes';index=json.loads((shelf/'index.json').read_text())
    offered={v:shelf/f'{r}.json' for v,r in index['stock'].items()}
    assert index['current'] in index['stock'].values() and all((shelf/f'{v}.json').exists() for v in index['versions'])
    # The page's text before the recipes load is the current release's.
    page=(ROOT/'patcher/index.html').read_text();current=json.loads((shelf/f"{index['current']}.json").read_text())
    want=current.get('stock_version','1.10');h=current['image_sha256']
    for text in (f'id="version">{index["current"]}<',f'id="footHash">{h[:8]}…{h[-7:]}<',f'class="want">{want}<',f'class="wantZip">L6_v{want}_E.zip<'):
        assert text in page,text
    # Each committed current recipe, from its own stock file where present.
    for version,path in offered.items():
        stock=ROOT/stock_target.TARGETS[version]['source'];recipe=json.loads(path.read_text())
        assert recipe['stock_sha256']==stock_target.TARGETS[version]['sha'] and recipe.get('stock_version','1.10')==version
        if not stock.exists():cases.append(dict(case=f'committed_recipe_for_v{version}',skipped=f'no {stock.relative_to(ROOT)}'));continue
        out=node_build(node,stock,path,*[p for v,p in offered.items() if v!=version])
        assert out['hash']==recipe['image_sha256'] and out['bytes']==recipe['image_bytes'] and out['stock']==recipe['stock_sha256'],out
        assert out['chosen']==recipe['version'] and out['stock_version']==version,out
        cases.append(dict(case=f'node_rebuilds_the_committed_recipe_for_v{version}_and_chooses_it_by_the_stock_hash',version=recipe['version'],**out))
    # The release made from v1.20, from the current build: a format 2 recipe
    # (two DSP edits, the linked limiters) that names its stock version.
    from build_master_trial import trial
    import recipe as recipes
    image,_,report,t=trial('release')
    linked=recipes.make(STOCK.read_bytes(),image,t['pack'],report['version'])
    assert linked['format']==2 and linked['stock_version']=='1.20' and len(linked['span']['dsp_edits'])==2
    assert all(len(recipes.unb64(e[1]))==12 for e in linked['span']['dsp_edits'])
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'release.json';path.write_text(json.dumps(linked))
        out=node_build(node,STOCK,path,*[p for v,p in offered.items() if v!='1.20'])
    assert out['hash']==linked['image_sha256']==report['trial_sha256'] and out['chosen']==report['version'] and out['stock_version']=='1.20',out
    cases.append(dict(case='node_rebuilds_the_v120_release_recipe_with_its_two_DSP_edits',edits=linked['span']['dsp_edits'],**out))
    import zipfile
    with tempfile.TemporaryDirectory() as tmp:
        zips=[]
        for name,method in (('deflated.zip',zipfile.ZIP_DEFLATED),('stored.zip',zipfile.ZIP_STORED)):
            z=Path(tmp)/name;zips.append(str(z))
            with zipfile.ZipFile(z,'w',method) as f:f.writestr('L6_v1.20_E/readme.txt','x');f.write(STOCK,'L6_v1.20_E/L6.BIN')
        r=subprocess.run([node,str(Path(__file__).with_name('patcher_mixer.mjs')),*zips],capture_output=True,text=True,timeout=300)
    if r.returncode:sys.exit(r.stdout+r.stderr)
    m=json.loads(r.stdout)
    assert (m['before'],m['enter'],m['during'],m['written'],m['exit']['state'],m['after'],m['only_fixed'])==(0,'acknowledged',1,True,0,0,True),m
    assert (m['enter_again'],m['exit_when_out']['state'],m['windows_names'],m['windows_key'])==('already',0,0,'MIDI2 (L6)'),m
    assert (m['other_ports_untouched'],m['first_state'],m['two'],m['two_silent'],m['busy'])==(True,0,'several',True,'busy'),m
    assert m['zip_deflated']==m['zip_stored']==hashlib.sha256(STOCK.read_bytes()).hexdigest()==stock_target.STOCK_SHA,m
    assert (m['denied'],m['absent'],m['not_card'],m['card_check'],m['supported'])==('permission','absent','not-card',True,[True,False,False]),m
    cases.append(dict(case='send_to_the_mixer_enters_writes_checks_and_leaves_transfer_mode_with_fixed_messages_on_the_editor_port_only',**m))
    # A case skipped for want of its stock file is not a group, and is named.
    ran=[c for c in cases if 'skipped' not in c];skipped=[f"{c['case']}: {c['skipped']}" for c in cases if 'skipped' in c]
    (ROOT/'analysis/patcher_verification.json').write_text(json.dumps(dict(passed=True,groups=len(ran),skipped=skipped,results=cases),indent=2)+'\n')
    print(json.dumps(dict(passed=True,groups=len(ran),**(dict(skipped=skipped) if skipped else {}))))
if __name__=='__main__':main()
