// Tune the sound tracker for a recognizer without overfitting: pick settings on
// the first half of the hymns, then report the score on the second half.
// Usage: node tune_sounds.mjs BOOK.json PHONES.json TRUTH.json
import { readFileSync } from 'node:fs';
import { SoundTracker } from '../../src/sounds.js';

const [bookPath, phonesPath, truthPath] = process.argv.slice(2);
const book = JSON.parse(readFileSync(bookPath, 'utf8'));
const phones = JSON.parse(readFileSync(phonesPath, 'utf8'));
const truth = JSON.parse(readFileSync(truthPath, 'utf8'));
const ids = book.paragraphs.map((p) => p.id), idx = Object.fromEntries(ids.map((id, i) => [id, i]));
const hymns = [...new Set(truth.map((r) => r.id.split('-')[0]))];
const half = new Set(hymns.slice(0, Math.ceil(hymns.length / 2)));

function score(window, maxCost, part, vowelGap = 1) {
  const tr = new SoundTracker(book, { maxCost, vowelGap });
  let ok = 0, n = 0;
  for (let t = 2; t <= truth.at(-1).end + 0.5; t += 1) {
    tr.locate(phones.filter(([s]) => s >= t - window && s < t).map(([, p]) => p));
    const said = truth.filter((r) => r.start <= t - 0.5).at(-1);
    if (!said) continue;
    const inFirst = half.has(said.id.split('-')[0]);
    if ((part === 'first') !== inFirst && part !== 'all') continue;
    n++; ok += Math.abs(idx[said.id] - tr.para) <= 1;
  }
  return ok / n;
}

let best = null;
for (const window of [4, 5, 6, 8]) for (const maxCost of [0.45, 0.55, 0.65]) for (const vowelGap of [1, 0.5, 0.3]) {
  const s = score(window, maxCost, 'first', vowelGap);
  if (!best || s > best.s) best = { window, maxCost, vowelGap, s };
}
const pct = (x) => `${Math.round(100 * x)}%`;
console.log(`default (5 s, 0.55): first half ${pct(score(5, 0.55, 'first'))}, second half ${pct(score(5, 0.55, 'second'))}, all ${pct(score(5, 0.55, 'all'))}`);
console.log(`tuned on first half: window ${best.window} s, maxCost ${best.maxCost}, vowelGap ${best.vowelGap} -> first ${pct(best.s)}, ` +
  `SECOND (unseen) ${pct(score(best.window, best.maxCost, 'second', best.vowelGap))}, all ${pct(score(best.window, best.maxCost, 'all', best.vowelGap))}`);
