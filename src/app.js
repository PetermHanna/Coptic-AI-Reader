import { Matcher, tokenize } from './matcher.js';
import { SoundTracker } from './sounds.js';

const $ = (id) => document.getElementById(id);

// Book columns to match against for each recognizer language. No recognizer
// knows Coptic, but the Arabic one writes Coptic sounds in Arabic letters,
// which match the "Coptic in Arabic letters" text; same for English/Latin.
const MATCH_LANGS = {
  'ar-EG': ['ar', 'cop_ar'],
  'de-DE': ['de'],
  'en-US': ['en', 'cop_lat'],
};
const COPTIC_KEYS = ['cop', 'cop_lat', 'cop_ar'];
const COLUMN_NAMES = { en: 'English', de: 'Deutsch', cop: 'Ⲙⲉⲧⲣⲉⲙⲛ̀ⲭⲏⲙⲓ', ar: 'العربية' };

const settings = Object.assign(
  { thirdLang: 'en', copticScript: 'cop', speechLang: 'ar-EG', fontSize: 17, showWest: true, showCop: true, showAr: true },
  JSON.parse(localStorage.getItem('reader-settings') || '{}'),
);
const save = () => localStorage.setItem('reader-settings', JSON.stringify(settings));

let book, bookUrl, recognition, listening = false, wakeLock = null, demoTimer = null;
let matcher = null, soundTracker = null;   // built when first needed (big books take a moment)
let position = 0;        // the row being read
let cellKeys = [];       // cellKeys[para] = text key shown in each column, in column order
let sections = [];       // [{ pi, title, path, page }] in book order
let sectionAt = [];      // sectionAt[para] = index into sections
let currentRow = null, currentWords = [];
let autoFollow = true;   // false while the user scrolls away by hand

function getMatcher() {
  if (!matcher) { matcher = new Matcher(book); matcher.jumpTo(position); }
  return matcher;
}
function getTracker() {
  // settings tuned on real Coptic recordings for the ZIPA model (research/step1)
  if (!soundTracker) { soundTracker = new SoundTracker(book, { maxCost: 0.45, vowelGap: 0.5 }); soundTracker.jumpTo(position); }
  return soundTracker;
}
// Move the reading position (a tap on a row, the contents list, or a match).
function moveTo(pi, from) {
  position = pi;
  if (from !== matcher) matcher?.jumpTo(pi);
  if (from !== soundTracker) soundTracker?.jumpTo(pi);
  rememberPosition();
}
let saveTimer = null;
function rememberPosition() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { (settings.positions ||= {})[bookUrl] = position; save(); }, 1500);
}
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

// ---------- rendering ----------

function columns() {
  const cols = [];
  if (settings.showWest) cols.push('west');
  if (settings.showCop) cols.push('cop');
  if (settings.showAr) cols.push('ar');
  return cols;
}

// Third column language: the chosen one, or English if the book lacks it.
function third() {
  const has = (l) => book?.languages?.[l] || book?.paragraphs?.some((p) => p.text[l]);
  return has(settings.thirdLang) ? settings.thirdLang : 'en';
}

// Which text key is shown in a column for paragraph p.
function keyFor(col, p) {
  if (col === 'west') return third();
  if (col === 'ar') return 'ar';
  const order = [settings.copticScript, ...COPTIC_KEYS.filter((k) => k !== settings.copticScript)];
  return order.find((k) => p.text[k]) || settings.copticScript;
}

const colLang = (col) => (col === 'west' ? third() : col);
const isRtl = (key) => key === 'ar' || key === 'cop_ar';

function localized(obj, lang) {
  if (!obj) return '';
  if (typeof obj === 'string') return obj;
  return obj[lang] || obj.en || Object.values(obj)[0] || '';
}

function renderHeader() {
  const head = $('colhead');
  head.innerHTML = '';
  for (const col of columns()) {
    const d = document.createElement('div');
    d.className = `cell col-${col}`;
    d.textContent = COLUMN_NAMES[colLang(col)];
    if (col === 'west' && third() !== settings.thirdLang) d.textContent += ` (no ${COLUMN_NAMES[settings.thirdLang]} in this book)`;
    if (col === 'ar') d.dir = 'rtl';
    head.append(d);
  }
  head.style.setProperty('--cols', columns().length || 1);
  $('westName').textContent = COLUMN_NAMES[settings.thirdLang];
}

// The whole book is built as one HTML string: much faster on a phone than
// creating tens of thousands of elements one by one. Rows off screen are not
// laid out (content-visibility in style.css), and words become separate
// elements only in the row being read.
function renderBook() {
  const main = $('book');
  const cols = columns();
  main.style.setProperty('--cols', cols.length || 1);
  cellKeys = []; sections = []; sectionAt = [];
  currentRow = null; currentWords = [];
  const html = [];
  let lastRole = null;
  book.paragraphs.forEach((p, pi) => {
    if (p.section) {
      const title = localized(p.section, 'en');
      sections.push({ pi, title, path: p.section.path || '', page: p.page });
      lastRole = null;
      const sid = `s-${sections.length - 1}`;
      const langs = typeof p.section === 'string' ? [] : Object.keys(p.section).filter((k) => k !== 'path');
      if (langs.length < 2) { // a title in one language is shown once, across all columns
        html.push(`<div class="row section single" id="${sid}"><div class="cell">${esc(title)}</div></div>`);
      } else {
        html.push(`<div class="row section" id="${sid}">`);
        for (const col of cols) {
          const lang = colLang(col);
          const t = localized(p.section, lang) || title;
          html.push(`<div class="cell col-${col}"${col === 'ar' ? ' dir="rtl"' : ''}>${esc(t)}</div>`);
        }
        html.push('</div>');
      }
    }
    sectionAt[pi] = sections.length - 1;
    if (p.kind === 'rubric') { // instructions in the book, not spoken
      html.push(`<div class="row rubric" id="p-${pi}">${esc(p.text.en || '')}</div>`);
      lastRole = null;
      return;
    }
    // the speaker is named where it changes, as in the printed book
    const role = p.role && p.role !== lastRole && book.roles?.[p.role] ? book.roles[p.role] : null;
    if (p.role) lastRole = p.role;
    const keys = cols.map((col) => keyFor(col, p));
    cellKeys[pi] = keys;
    html.push(`<div class="row para${role ? ' speaker' : ''}" id="p-${pi}">`);
    cols.forEach((col, k) => {
      const key = keys[k], t = p.text[key] || '';
      const r = role ? ` data-role="${esc(localized(role, colLang(col)))}"` : '';
      html.push(`<div class="cell col-${col} key-${key}${t ? '' : ' empty'}"${isRtl(key) ? ' dir="rtl"' : ''}${r}>${esc(t)}</div>`);
    });
    html.push('</div>');
  });
  main.innerHTML = html.join('');
  renderHeader();
  $('contentsList').innerHTML = '';   // rebuilt when opened
  highlight({ para: position }, true);
}

$('book').addEventListener('click', (e) => {
  const row = e.target.closest('.para');
  if (!row) return;
  const pi = +row.id.slice(2);
  moveTo(pi);
  autoFollow = true;
  highlight({ para: pi }, true);
});

// ---------- highlighting ----------

// Split a cell's text into word spans only when needed (keeps big books light).
const spanCache = new WeakMap();
function wordSpans(cell) {
  if (spanCache.has(cell)) return spanCache.get(cell);
  const spans = [];
  const text = cell.textContent;
  cell.textContent = '';
  for (const w of text.split(/(\s+)/)) {
    if (!w.trim()) { cell.append(w); continue; }
    const span = document.createElement('span');
    span.textContent = w;
    cell.append(span);
    // one shown word can be several matcher tokens ("Lord's" -> lord, s)
    for (let i = 0; i < Math.max(1, tokenize(w).length); i++) spans.push(span);
  }
  spanCache.set(cell, spans);
  return spans;
}

function highlight({ para, lang, idx }, instant = false) {
  const row = $(`p-${para}`);
  if (!row) return;
  if (row !== currentRow) {
    currentRow?.classList.remove('current');
    row.classList.add('current');
    currentRow = row;
    showSection(para);
  }
  for (const w of currentWords) w.classList.remove('word-now');
  currentWords = [];
  // mark the word in whichever column shows the text that was matched
  if (lang) {
    (cellKeys[para] || []).forEach((key, k) => {
      if (key !== lang) return;
      const span = wordSpans(row.children[k])[idx];
      if (span) { span.classList.add('word-now'); currentWords.push(span); }
    });
  }
  if (autoFollow) scrollToRow(row, instant);
  else $('backToCurrent').hidden = false;
}

// The top bar names the part of the service being read.
function showSection(para) {
  const s = sections[sectionAt[para]];
  $('sectionName').textContent = s ? s.title : '';
}

function scrollToRow(row, instant) {
  // Off-screen rows only have estimated heights, so: jump (or glide if near),
  // then correct twice once the rows around the target are really laid out.
  const target = () => {
    const top = row.getBoundingClientRect().top + window.scrollY;
    const offset = $('topbar').offsetHeight + $('colhead').offsetHeight + window.innerHeight * 0.18;
    return Math.max(0, top - offset);
  };
  const far = Math.abs(target() - window.scrollY) > window.innerHeight * 2;
  programmaticScroll = true;
  window.scrollTo({ top: target(), behavior: instant || far ? 'auto' : 'smooth' });
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (far) window.scrollTo({ top: target(), behavior: 'auto' });
    setTimeout(() => {
      if (far) window.scrollTo({ top: target(), behavior: 'auto' });
      clearTimeout(scrollTimer);
      scrollTimer = setTimeout(() => (programmaticScroll = false), 700);
    }, 120);
  }));
  $('backToCurrent').hidden = true;
}

// If the user scrolls by hand, stop auto-scrolling until they ask for it again.
let programmaticScroll = false, scrollTimer;
window.addEventListener('scroll', () => {
  if (programmaticScroll) return;
  const row = currentRow;
  if (!row) return;
  const r = row.getBoundingClientRect();
  const visible = r.bottom > 0 && r.top < window.innerHeight;
  autoFollow = visible;
  $('backToCurrent').hidden = visible;
}, { passive: true });

$('backToCurrent').onclick = () => {
  autoFollow = true;
  $('backToCurrent').hidden = true;
  if (currentRow) scrollToRow(currentRow);
};

// ---------- following ----------

function onHeard(text, languages = MATCH_LANGS[settings.speechLang]) {
  $('heard').textContent = text.split(/\s+/).slice(-9).join(' ');
  $('heard').classList.toggle('show', !!text);
  const m = getMatcher();
  const r = m.locate(text, { languages });
  if (r) {
    moveTo(r.para, m);
    highlight(r);
    setStatus(`Following · ${Math.round(Math.min(r.score, 1) * 100)}% sure`);
  }
}

// The recognizer sends partial results many times a second: search at most
// every 350 ms, always with the newest words, so a slow phone never falls behind.
let pendingText = null, searchTimer = null;
function heardLater(text) {
  pendingText = text;
  if (searchTimer) return;
  searchTimer = setTimeout(() => {
    searchTimer = null;
    const t = pendingText;
    pendingText = null;
    if (t) onHeard(t);
  }, 350);
}

function setStatus(s) { $('status').textContent = s; }

// Free speech recognition built into Chrome / Android / Safari.
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

// Inside the Android app, `Native` (MainActivity) provides the listeners:
// Android's speech recognizer for Arabic/German/English, and the on-phone
// AI sound model for Coptic. It calls back the functions below.
const NATIVE = window.Native;
window.nativeHeard = (text) => heardLater(text);
window.nativeSounds = (json) => {
  const phones = JSON.parse(json);
  $('heard').textContent = '♪ ' + phones.join('');
  $('heard').classList.toggle('show', phones.length > 0);
  const t = getTracker();
  const r = t.locate(phones);
  if (r) {
    moveTo(r.para, t);
    highlight({ para: r.para });
    setStatus('Following the Coptic by sound');
  }
};
window.nativeStatus = (msg) => setStatus(msg);
window.nativeStopped = (msg) => { if (listening) { stopListening(); if (msg) setStatus(msg); } };

function startListening() {
  stopDemo();
  if (settings.speechLang === 'cop') getTracker(); else getMatcher();
  if (NATIVE) {
    NATIVE.start(settings.speechLang);
    listening = true;
    $('listen').setAttribute('aria-pressed', 'true');
    $('listenLabel').textContent = 'Stop';
    setStatus(settings.speechLang === 'cop' ? 'Listening for Coptic…' : 'Listening…');
    return;
  }
  if (settings.speechLang === 'cop') { setStatus('Coptic by sound works in the Android app.'); return; }
  if (!SR) { setStatus('No speech recognition in this browser. Use Chrome on Android.'); return; }
  recognition = new SR();
  recognition.lang = settings.speechLang;
  recognition.continuous = true;
  recognition.interimResults = true;
  let finalText = '';
  recognition.onresult = (e) => {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      if (e.results[i].isFinal) finalText += ' ' + e.results[i][0].transcript;
      else interim += ' ' + e.results[i][0].transcript;
    }
    finalText = finalText.split(/\s+/).slice(-30).join(' ');
    heardLater((finalText + interim).trim());
  };
  recognition.onerror = (e) => {
    if (e.error === 'not-allowed') { stopListening(); setStatus('Microphone permission was denied.'); }
  };
  recognition.onend = () => { if (listening) setTimeout(() => recognition?.start(), 250); };
  recognition.start();
  listening = true;
  $('listen').setAttribute('aria-pressed', 'true');
  $('listenLabel').textContent = 'Stop';
  setStatus('Listening…');
  navigator.wakeLock?.request('screen').then((l) => (wakeLock = l)).catch(() => {});
}

function stopListening() {
  listening = false;
  NATIVE?.stop();
  recognition?.stop();
  recognition = null;
  wakeLock?.release();
  $('listen').setAttribute('aria-pressed', 'false');
  $('listenLabel').textContent = 'Listen';
  setStatus('Stopped');
}

// Demo: "read" the book aloud at speaking pace through the real matcher,
// switching language per row the way a service does.
function startDemo() {
  if (listening) stopListening();
  const plan = [];
  const langs = ['cop_lat', settings.thirdLang, 'ar'];
  const from = position;
  book.paragraphs.forEach((p, i) => {
    if (i < from || p.kind === 'rubric') return;   // instructions are not read aloud
    // rotate the preferred language per row, use the first one the row has
    const prefer = langs.map((_, k) => langs[(i + k) % langs.length]);
    const lang = prefer.find((l) => p.text[l]);
    if (lang) for (const w of p.text[lang].split(/\s+/)) plan.push([w, lang]);
  });
  getMatcher();
  moveTo(from);
  autoFollow = true;
  window.closeSettings();
  let i = 0, heard = [];
  $('demo').textContent = '■ Stop the demo';
  setStatus('Demo: following a simulated service');
  demoTimer = setInterval(() => {
    if (i >= plan.length) { stopDemo(); setStatus('Demo finished'); return; }
    const [w, lang] = plan[i++];
    heard = [...heard.slice(-20), w];
    onHeard(heard.join(' '), [lang]);
  }, 380);
}

function stopDemo() {
  clearInterval(demoTimer);
  demoTimer = null;
  $('demo').textContent = '▶ Demo: play through the book';
}

// ---------- settings ----------

function applySettings() {
  document.documentElement.style.setProperty('--font', settings.fontSize + 'px');
  for (const id of ['thirdLang', 'copticScript', 'speechLang', 'fontSize']) $(id).value = settings[id];
  for (const id of ['showWest', 'showCop', 'showAr']) $(id).checked = settings[id];
}

for (const id of ['thirdLang', 'copticScript', 'speechLang']) {
  $(id).onchange = () => {
    settings[id] = $(id).value; save();
    if (id === 'speechLang' && listening) { stopListening(); startListening(); }
    if (id !== 'speechLang') renderBook();
  };
}
for (const id of ['showWest', 'showCop', 'showAr']) {
  $(id).onchange = () => { settings[id] = $(id).checked; save(); renderBook(); };
}
$('fontSize').oninput = (e) => { settings.fontSize = +e.target.value; save(); applySettings(); };
// Settings panel: opens under the real top bar; closes with ⚙, Done, a tap on
// the book, or the phone's Back button (MainActivity calls closeSettings()).
// Every change is saved the moment it is made.
function syncTopbar() {
  document.documentElement.style.setProperty('--topbar', $('topbar').offsetHeight + 'px');
}
const PANELS = { settings: 'menu', contents: 'contentsButton' };
function openPanel(id) {
  window.closeSettings();
  syncTopbar();
  if (id === 'contents') fillContents();
  $(id).hidden = false;
  $(PANELS[id]).setAttribute('aria-expanded', 'true');
  if (id === 'contents') {
    $('contentsList').querySelector('.here')?.scrollIntoView({ block: 'center' });
  }
}
// Closes whichever panel is open; the phone's Back button calls this too.
window.closeSettings = () => {
  let closed = false;
  for (const [id, button] of Object.entries(PANELS)) {
    if (!$(id).hidden) { $(id).hidden = true; $(button).setAttribute('aria-expanded', 'false'); closed = true; }
  }
  return closed;
};
$('menu').onclick = () => ($('settings').hidden ? openPanel('settings') : window.closeSettings());
$('contentsButton').onclick = () => ($('contents').hidden ? openPanel('contents') : window.closeSettings());
$('settingsDone').onclick = () => window.closeSettings();
$('book').addEventListener('click', (e) => { if (window.closeSettings()) e.stopPropagation(); }, true);

// Contents: every section of the book; a tap moves the reading position there.
function fillContents() {
  const list = $('contentsList');
  const here = sectionAt[position];
  if (!list.childElementCount) {
    const html = [];
    let path = null;
    sections.forEach((s, i) => {
      if (s.path && s.path !== path) html.push(`<div class="group">${esc(s.path)}</div>`);
      path = s.path;
      html.push(`<button type="button" data-i="${i}">${esc(s.title)}${s.page ? `<span class="pg">${s.page}</span>` : ''}</button>`);
    });
    list.innerHTML = html.join('') || '<p class="none">This book has no sections.</p>';
  }
  list.querySelector('.here')?.classList.remove('here');
  list.querySelector(`[data-i="${here}"]`)?.classList.add('here');
  $('contentsFilter').value = '';
  filterContents();
}
function filterContents() {
  const q = $('contentsFilter').value.trim().toLowerCase();
  for (const el of $('contentsList').children) {
    el.hidden = !!q && (el.classList.contains('group') || !el.textContent.toLowerCase().includes(q));
  }
}
$('contentsFilter').oninput = filterContents;
$('contentsList').onclick = (e) => {
  const b = e.target.closest('button[data-i]');
  if (!b) return;
  const s = sections[+b.dataset.i];
  // the first spoken row of the section (skip instructions)
  let pi = s.pi;
  while (pi < book.paragraphs.length - 1 && book.paragraphs[pi].kind === 'rubric') pi++;
  window.closeSettings();
  moveTo(pi);
  autoFollow = true;
  highlight({ para: pi }, true);
  const head = $(`s-${+b.dataset.i}`);   // show the section title too
  if (head) {
    programmaticScroll = true;
    window.scrollTo({ top: head.getBoundingClientRect().top + window.scrollY - $('topbar').offsetHeight - $('colhead').offsetHeight - 8 });
  }
};
window.addEventListener('resize', syncTopbar);
syncTopbar();
$('listen').onclick = () => (listening ? stopListening() : startListening());
$('demo').onclick = () => (demoTimer ? stopDemo() : startDemo());
$('simForm').onsubmit = (e) => { e.preventDefault(); onHeard($('simText').value, undefined); };
$('bookFile').onchange = async (e) => {
  const f = e.target.files[0];
  if (f) loadBook(JSON.parse(await f.text()));
};
document.addEventListener('visibilitychange', () => {
  if (listening && document.visibilityState === 'visible') {
    navigator.wakeLock?.request('screen').then((l) => (wakeLock = l)).catch(() => {});
  }
});

function loadBook(data, url = null) {
  book = data;
  bookUrl = url;
  matcher = soundTracker = null;
  const saved = settings.positions?.[url];
  position = Number.isInteger(saved) && saved < book.paragraphs.length ? saved : 0;
  $('bookTitle').textContent = book.title || 'Coptic AI Reader';
  renderBook();
  // Prepare the listener for the chosen language once the book is on screen.
  clearTimeout(warmTimer);
  warmTimer = setTimeout(() => (settings.speechLang === 'cop' ? getTracker() : getMatcher()), 1500);
}
let warmTimer = null;

// Books shipped with the app (no other books are listed).
const BOOKS = [['books/kholagy.json', 'Kholagi'], ['books/tasbeha.json', 'Tasbeha']];
function listBooks() {
  $('bookSelect').innerHTML = '';
  for (const [file, name] of BOOKS) {
    const o = document.createElement('option');
    o.value = file;
    o.textContent = name;
    $('bookSelect').append(o);
  }
}

async function openBook(url) {
  setStatus('Opening book…');
  try {
    loadBook(await (await fetch(url)).json(), url);
    settings.book = url; save();
    setStatus('Tap “Listen” when the service begins');
  } catch {
    setStatus('Could not open that book');
  }
}

$('bookSelect').onchange = () => openBook($('bookSelect').value);

applySettings();
listBooks();
const startBook = BOOKS.some(([f]) => f === settings.book) ? settings.book : BOOKS[0][0];
$('bookSelect').value = startBook;
await openBook(startBook);

// Offline support (only on https or localhost; ignored elsewhere)
if (!window.Native && 'serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost')) {
  navigator.serviceWorker.register('sw.js').catch(() => {});
}
