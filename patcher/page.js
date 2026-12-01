// The patcher page: make the file, then send it to the mixer or copy it to
// the card. Loaded as a module from index.html (no inline script, so the
// page's Content Security Policy allows only this site's own code).
import { build, choose, sha256, stockVersion, PatchError } from './patcher.js';
import { Mixer, MixerError, supported, writeFirmware } from './mixer.js';
import { isZip, unzip } from './zip.js';

const $ = (id) => document.getElementById(id);
const short = (h) => h.slice(0, 8) + '…' + h.slice(-7);
const params = new URLSearchParams(location.search);
let recipes = null;   // the releases offered: one for each stock version (index.json "stock")
let url = null;
let made = null;   // the built image and its hash

// Section 3 shows one route: send to the mixer where the browser can, else
// (or on request) download and copy the file to the card yourself.
const canSend = supported();
let current = canSend ? 'send' : 'copy';
function route(r) {
  current = r;
  const send = r === 'send';
  $('send').hidden = !send || !made;
  $('sendWait').hidden = !send || Boolean(made);
  $('guide').hidden = send;
  $('downloadBox').hidden = !made;
  $('sendNo').hidden = canSend;
  $('toSend').hidden = !canSend;
}
route(current);

// ?version= offers that release alone; otherwise the current release for
// each stock version, so a v1.10 file someone kept still makes the last
// release made from v1.10.
// The first recipe is the one the page is about; the others (each a release
// for another stock version) load if they can and are offered after it.
async function fetchJson(path) {
  const r = await fetch(path, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}
async function loadRecipes() {
  const index = await fetchJson('recipes/index.json');
  const asked = index.versions.includes(params.get('version')) ? params.get('version') : null;
  const versions = asked ? [asked] : [...new Set([index.current, ...Object.values(index.stock || {})])];
  const first = await fetchJson(`recipes/${versions[0]}.json`);
  const others = await Promise.all(versions.slice(1).map((v) => fetchJson(`recipes/${v}.json`).catch(() => null)));
  recipes = [first, ...others.filter((r) => r && stockVersion(r) !== stockVersion(first))];
  describe();
  chooserState();
}

// The text that names Zoom's file follows the recipes offered.
const zipName = (r) => `L6_v${stockVersion(r)}_E.zip`;
function describe() {
  const [first, ...others] = recipes;
  $('version').textContent = first.version;
  for (const e of document.querySelectorAll('.want')) e.textContent = stockVersion(first);
  for (const e of document.querySelectorAll('.wantZip')) e.textContent = zipName(first);
  $('older').textContent = others.map((r) => ` If you kept Zoom's ${zipName(r)} from an earlier install, you can use it instead. It makes version ${r.version}.`).join('');
  $('works').textContent = `Zoom's L6 firmware v${[first, ...others].map(stockVersion).join(', or v')}`;
  $('footHash').textContent = recipes.map((r) => short(r.image_sha256)).join(' or ');
}

// The current step's numeral is red.
function setStep(n) {
  for (let i = 1; i <= 4; i++) $('n' + i).classList.toggle('now', i === n);
}

function show(which) {
  for (const id of ['done', 'wrong', 'mismatch']) $(id).hidden = id !== which;
}

// The L6.BIN inside Zoom's zip (any folder, any case), or the file itself.
async function stockFrom(file) {
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (isZip(bytes)) {
    const entries = await unzip(bytes, (name) => /(^|\/)l6\.bin$/i.test(name));
    const names = Object.keys(entries);
    const hashes = await Promise.all(names.map((n) => sha256(entries[n])));
    for (const r of recipes) {   // the page's own recipe first, if the zip holds several L6.BIN
      const i = hashes.indexOf(r.stock_sha256);
      if (i >= 0) return { bytes: entries[names[i]], label: `${file.name} → ${names[i]}` };
    }
    return { bytes: names.length ? entries[names[0]] : bytes, label: names.length ? `${file.name} → ${names[0]}` : file.name };
  }
  return { bytes, label: file.name };
}

async function handle(file) {
  if (!$('accept').checked || !recipes) return;
  $('status').textContent = 'Making the file…';
  show(null);
  made = null;
  route(current);
  let input;
  try { input = await stockFrom(file); } catch (e) {
    $('wrongDetail').textContent = `${file.name}: ${e.message}`;
    show('wrong');
    $('status').textContent = '';
    return;
  }
  const { bytes, label } = input;
  const fingerprint = await sha256(bytes);
  const recipe = choose(recipes, fingerprint);
  if (!recipe) {
    const known = recipes.map((r) => `v${stockVersion(r)} has ${short(r.stock_sha256)}`).join(', ');
    $('wrongDetail').textContent = `Details: you dropped ${label}, ${bytes.length.toLocaleString()} bytes, fingerprint ${short(fingerprint)}. Zoom's L6 ${known}.`;
    show('wrong');
    $('status').textContent = '';
    return;
  }
  try {
    const result = await build(bytes, recipe);
    if (url) URL.revokeObjectURL(url);
    url = URL.createObjectURL(new Blob([result.image], { type: 'application/octet-stream' }));
    $('download').href = url;
    $('stockFrom').textContent = `Zoom's L6 firmware v${stockVersion(recipe)}`;
    $('stockHash').textContent = `${label} · ${bytes.length.toLocaleString()} bytes · fingerprint ${short(result.stockHash)}`;
    $('sameLine').textContent = `The ${recipe.version} firmware file, checked`;
    $('imageHash').textContent = 'Matches the published file exactly · SHA-256 ' + result.hash;
    made = result;
    route(current);
    show('done');
    setStep(3);
    $('status').textContent = `Done: the ${recipe.version} firmware file is ready. Next, get it onto the card (step 3).`;
    $('install').scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (e) {
    $('mismatchDetail').textContent = e instanceof PatchError ? `${e.kind}: ${e.detail}` : String(e && e.message || e);
    show('mismatch');
    $('status').textContent = '';
  }
}

// The chooser works once the risks are accepted and the recipe is loaded.
function chooserState() {
  const on = $('accept').checked && Boolean(recipes);
  $('choose').disabled = !on;
  $('drop').classList.toggle('off', !on);
  $('dropNote').textContent = !$('accept').checked ? 'Tick the box above first. The file stays on your computer.'
    : recipes ? 'The file stays on your computer.' : 'Loading…';
}
$('accept').addEventListener('change', () => {
  chooserState();
  setStep(made ? 3 : $('accept').checked ? 2 : 1);
});
$('choose').addEventListener('click', () => $('file').click());
$('file').addEventListener('change', (e) => { if (e.target.files[0]) handle(e.target.files[0]); e.target.value = ''; });
const drop = $('drop');
drop.addEventListener('dragover', (e) => { e.preventDefault(); if (!$('choose').disabled) drop.classList.add('over'); });
drop.addEventListener('dragleave', () => drop.classList.remove('over'));
drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); if (e.dataTransfer.files[0]) handle(e.dataTransfer.files[0]); });
$('download').addEventListener('click', () => setStep(4));
$('toCopy').addEventListener('click', () => route('copy'));
$('toSendLink').addEventListener('click', () => route('send'));

// Send to the mixer: each task unlocks the next.
let mixer = null;
let card = null;          // the folder written in task c
let warnedMounted = false;
function task(n, text, kind) {
  const t = $('t' + n);
  if (text !== undefined) t.textContent = text;
  t.classList.toggle('err', kind === 'err');
  const li = $('m' + n);
  li.classList.toggle('ok', kind === 'ok');
  li.classList.toggle('wait', kind === 'wait');
  li.classList.toggle('now', kind === 'now' || kind === 'err');
}
function unlock(n) { $('b' + n).disabled = false; task(n, undefined, 'now'); }
function failText(e) {
  if (e instanceof MixerError) {
    if (e.kind === 'permission') return 'The browser wasn\'t allowed to talk to the mixer. Click the icon at the left of the address bar, allow MIDI, and press Connect again.';
    if (e.kind === 'absent') return 'No mixer answered. Check that the L6 is switched on and plugged into this computer by USB, and that ZOOM L6 Editor is closed. Then press Connect again.';
    return e.message;
  }
  if (e && e.name === 'AbortError') return 'No folder was chosen. Press Choose and pick the card.';
  return (e && e.message) || String(e);
}
async function step(n, fn) {
  const b = $('b' + n);
  b.disabled = true;
  try { await fn(); } catch (e) { task(n, failText(e), 'err'); b.disabled = false; }
}
// Still able to list the card's folders: probably not ejected yet.
async function stillMounted(dir) {
  try { await dir.getDirectoryHandle('SOUND_PAD'); return true; } catch { return false; }
}
$('b1').addEventListener('click', () => step(1, async () => {
  task(1, 'Connecting…', 'now');
  mixer = await Mixer.connect();
  task(1, 'Connected.', 'ok');
  if (mixer.firstState === 1) { task(2, 'Already in File Transfer Mode.', 'ok'); unlock(3); } else unlock(2);
}));
$('b2').addEventListener('click', () => step(2, async () => {
  task(2, 'Asking the L6…', 'now');
  await mixer.enter();
  task(2, 'The mixer is in File Transfer Mode. Wait a few seconds for the card to appear on this computer as a drive, then press Choose.', 'ok');
  unlock(3);
}));
$('b3').addEventListener('click', () => step(3, async () => {
  const dir = await window.showDirectoryPicker({ id: 'l6-card', mode: 'readwrite' });
  task(3, 'Writing L6.BIN…', 'now');
  const back = await writeFirmware(dir, made.image, sha256);
  if (back.hash !== made.hash || back.bytes !== made.image.length) throw new MixerError('verify', 'The copy on the card didn\'t check out. Press Choose and write it again.');
  card = dir;
  task(3, `L6.BIN written to the card${dir.name ? ` “${dir.name}”` : ''} and checked.`, 'ok');
  $('ejected').disabled = false;
  task(4, undefined, 'now');
}));
$('ejected').addEventListener('change', () => { $('b4').disabled = !$('ejected').checked; });
$('b4').addEventListener('click', () => step(4, async () => {
  if (card && !warnedMounted && await stillMounted(card)) {
    warnedMounted = true;
    throw new MixerError('mounted', 'The card still seems to be in use on this computer. Eject it first (⏏ in Finder, or Safely Remove Hardware on Windows). If you already have, press Leave again.');
  }
  task(4, 'Leaving File Transfer Mode… this can take up to a minute while the mixer reconnects over USB.', 'now');
  const r = await mixer.exit();
  if (r.state === 0) {
    task(4, 'Done. The mixer is back to normal and the file is on the card.', 'ok');
    $('sendNext').hidden = false;
    setStep(4);
  } else if (r.state === 1) {
    throw new MixerError('exit', 'The mixer is still in File Transfer Mode. Make sure the card is ejected, then press Leave again.');
  } else {
    throw new MixerError('exit', 'The mixer hasn\'t reconnected yet. Wait a few seconds, then press Leave again.');
  }
}));

loadRecipes().catch(() => { $('status').textContent = 'This page couldn\'t load the data it needs. Check your internet connection and reload the page.'; });
