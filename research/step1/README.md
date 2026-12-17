# Step 1: Can a free AI follow a Coptic service by sound?

**Idea.** The app doesn't need to understand Coptic. It only needs to find its place in a text it already has. So:

1. A free, open-source model turns the audio into *sounds* (phonemes), whatever the language.
2. The book text is turned into sounds too. Coptic uses pronunciation rules (`phonetics.py`, Greco-Bohairic church pronunciation); German and Arabic use espeak-ng.
3. Every second, the last 5 s of heard sounds are fuzzy-matched against the whole book. Similar sounds count as equal (b/p, s/ʃ, e/ɛ…).
4. The position moves forward through the book. Jumping elsewhere costs extra and needs a second confirmation (`track.py`).

## Results on a synthetic service (computer voice)

12 rows (9 Coptic, 1 German, 2 Arabic), about 5 s each, with a skip of two rows. Score = share of 1-second ticks where the app shows the row being read. Most remaining misses are the 1–3 s it takes to lock on at the start of each new row.

| Audio | Allosaurus (2020, 40 MB) | wav2vec2 XLSR-53 phoneme (300M params) |
|---|---|---|
| clean | 64% | **79%** |
| hall echo | 49% | **81%** |
| echo + light noise | 49% | **74%** |
| heavy echo + noise | 37% | 46% |

With wav2vec2, every row is found within 1–3 s, including the German and Arabic rows and the skipped section.

**Caveat.** This is synthetic speech, and the Coptic audio was generated from the same pronunciation rules used for matching, which flatters the result. **The real test is a recording of an actual service**, which is the next step.

## Real recordings (archangelmichaelchurch.net audio library)

**St. Gregory Liturgy, Fr. Sidrak Ibrahim, part 1 (57 min, old cassette transfer)**

- Whisper (free speech AI) transcribes the **Arabic** parts well, e.g. the Gospel at 20:00 and the Prayer of Reconciliation at 30:00. On **Coptic chant** it produces nonsense ("no, no, no…"). Ordinary speech AI can't follow Coptic.
- The wav2vec2 sound model hears only **2.3 sounds/s** (normal speech has about 10–12). The recording has almost no treble: the band above 3 kHz is 29 dB below the average level, and consonants live there. Spotting 12 well-known responses (`spot.py`) did no better than reversed or shuffled controls. **This recording is too degraded to follow.**

**tasbeha.org timed hymns: Liturgy of St. Basil in Coptic (Higher Institute of Coptic Studies)**

21 sections, 71 min, 277 Coptic lines, each timed against the recording by the site (`tasbeha_service.py`).

| Measure | Result |
|---|---|
| exact line shown | 27% |
| right line or a neighbour | 53% |
| **Creed (recited fast, 4.9 sounds/s)** | **99% within one line, 100% right hymn** |
| Pi-nishti, Aspasmos Adam, Evshes (moderate chant, 0.8–1.5 sounds/s) | 54–97% within one line, 75–100% right hymn |
| long melismatic chants (Tay-shory, Sotees Amen, Alleluia; 0.2–0.4 sounds/s) | 0% |

**Conclusion.** Sound matching follows *spoken and lightly chanted* Coptic well. Long melismatic hymns hold single vowels for many seconds, so there are almost no sounds to match. Those need a different method: match the *melody* of the live audio against reference recordings of the same hymn (chroma features + dynamic time warping, as in music score-following). tasbeha.org has timed reference recordings by several cantors.

## A lighter model for phones: ZIPA (December 2026)

wav2vec2 (300M parameters, 318 MB) made phones unresponsive. It was replaced by
**ZIPA small** (Zhu et al. 2025, `anyspeech/zipa-small-crctc-ns-700k`, 64M parameters,
8-bit, 71 MB), a multilingual phone recognizer (`recognize_zipa.py`; same 80-band features as `android/.../Fbank.kt`, which
reproduces them to within 0.0004, `FbankTest.kt`).

Same test as above (Liturgy of St. Basil, 71 min). Score = share of seconds on the
right line or a neighbour. Settings were tuned on the first half of the hymns only
(`tune_sounds.mjs`) and checked on the second half, which the tuning never saw.

| | wav2vec2 XLSR-53 | ZIPA small |
|---|---|---|
| size in the app | 318 MB | **71 MB** |
| one 4 s step (2 laptop cores) | 0.55 s | **0.10 s** |
| app memory (desktop test, incl. Java) | 186 MB | **121 MB** |
| default settings | 54% | 38% |
| tuned, unseen half | 56–63% | **62%** |

ZIPA needed two changes to reach this: its output frames are 20 ms (not 40 ms), and
a "blank penalty" of 3 (the recognizer otherwise reports silence during sung
vowels). Penalty 2 scored 43% on the unseen half and 4 scored 49%, so 3 was kept. In
the app: 4 s windows every second, `maxCost 0.45`, `vowelGap 0.5` (an extra or missing
vowel costs half: chant stretches vowels). End to end (the app in a browser, the
Kholagi open, the recording's sounds fed in every second), the Creed is followed
through all 11 of its rows.

**Licence.** The ZIPA weights are CC BY-NC-SA 4.0 (free for non-commercial use, credit
the authors, share changes alike). The app is free and non-commercial; a paid app
would need a different model.

## German with real voices (Multilingual LibriSpeech, `make_reading_test.py`)

Book = 241 passages read aloud by real people; service = 40 passages in order (10.6 min) with one skipped section, plus hall echo and noise.

| Method | Right passage shown | Lock-on |
|---|---|---|
| words (Whisper-small + the app's `src/matcher.js`, `track_words.mjs`) | **94%** | median 1 s, all 40 found |
| sounds (wav2vec2 + `track.py`), clean | 90% | median 1 s, all 40 found |
| sounds, hall echo + noise | 90% | median 1 s, all 40 found |

German can be followed reliably. English uses the same path (`phonetics.py` already supports `en`).

## Run

```bash
pip install allosaurus transformers soundfile   # + apt install espeak-ng ffmpeg
python -m allosaurus.bin.download_model -m uni2005
python synth.py OUT                         # make test audio + truth.json
HF_HUB_DISABLE_XET=1 python track.py OUT/service_hall.wav OUT/truth.json --model w2v --verbose
```
