# Coptic AI Reader

An app for church: it **listens to the service and shows you where you are in the prayer book**. It highlights the paragraph and the word being read right now, and keeps scrolling as the service goes on.

![screenshot](docs/screenshot.png)

**Reading screen:** three columns, **English or German | Coptic | Arabic**, like a printed service book.
- The row being read is framed in gold and the current word is marked. The top bar names the part of the service (e.g. "Kholagi · Prayer of the Fraction").
- The page scrolls to keep it in view. If you scroll by hand, auto-follow pauses until you tap "Back to current".
- ☰ contents: every section of the book, grouped (Vespers & Matins Incense, Liturgy of St. Basil, Fractions…), with a search box. Tap one to start following from there. Tapping any row does the same.
- ⚙ settings: book; third column (English / Deutsch); Coptic in Coptic, Latin or Arabic letters; the language being spoken; text size; show or hide each column. "Try it without a service" has a demo that plays through the book from where you are.
- The speaker (Priest, Deacon, People, Reader) is named where it changes, as in the printed book.
- The app remembers where you were in each book.
- Coptic and Arabic fonts are bundled (`fonts/`, SIL Open Font License), so it works offline.

| Following the Prayer of the Fraction | ☰ Contents |
|---|---|
| ![](docs/phone-portrait.png) | ![](docs/phone-contents.png) |

## Project status (December 2026)

**Books in the app: Kholagi and Tasbeha.**
- **Kholagi** (`books/kholagy.json`): the full Euchologion in English | Coptic | Arabic: Vespers & Matins Incense, the Doxologies, the Liturgies of St. Basil, St. Gregory and St. Cyril, the Fractions, other prayers and blessings (243 sections, 3,811 prayer rows, 887 instructions). Converted by `tools/kholagy_pdf.py` from *The Holy Euchologion (Contemporary English Version)*, Coptic Orthodox Diocese of the Midlands, UK (ukmidcopts.org), reproduced by permission of copticbook.net.
  - **Checked word by word against a second, independent reading of the PDF** (`tools/verify_kholagy.py`): English 76,554 words, Coptic 38,548 words and Arabic 38,664 words, with no wrong word left in the app. Details, what was fixed and the known limits: [docs/kholagy-verification.md](docs/kholagy-verification.md).
  - Arabic is shown **without vowel marks (tashkeel)**: the PDF does not record which letter a mark belongs to, so they would often land on the wrong letter. Every letter is as printed.
  - The PDF is marked "do not allow text extraction" by its publisher. Before sharing the app beyond your own use, ask the Diocese of the Midlands or copticbook.net for permission to use the text in an app, or keep this repository private.
- **Tasbeha** (`books/tasbeha.json`): the Psalmody, copied word for word from the tasbeha.org hymn library (Coptic, Latin-letter Coptic, English, Arabic). Hymns are **ordered as the site lists them, not necessarily as in a service**; check before use in a service.
- **Agbya: not done.** Source found: St. Bishoy, Canada, `Rites_Agpeya_Book.pdf` (saintbishoy.ca, Coptic | English | Arabic, 315 pages). Coptic is in the CS Avva Shenouda font (q=ϧ, ;=ⲑ, y=ⲏ, [=ϭ, ]=ϯ, s=ϣ, @=colon), and Arabic lam-alef ligatures come out reversed ("األرض"), which can be fixed from glyph positions. Needs its own converter like `tools/kholagy_pdf.py`.
- No German service texts yet. Full German | Coptic | Arabic texts would have to come from eGohm / the Diocese of Southern Germany.

**Following the service:**
- **Coptic by sound**, fully on the phone: the ZIPA small model (71 MB) turns the last 4 s of audio into sounds every second, and `src/sounds.js` finds them in the book's Coptic text. On a real 71-minute recording of the Liturgy of St. Basil it is on the right line or a neighbour 62% of the time (on lines the settings were not tuned on). Spoken and lightly chanted parts work best (the Creed is followed line by line); long melismatic hymns are not followed yet (they need melody matching). Details: `research/step1/README.md`.
- **Arabic, German, English by words**: Android's own speech recognizer, then `src/matcher.js` (94% right passage on real German voices with echo and noise).

**Lighter and quicker (December 2026)**, after the app became unresponsive on a phone with the earlier model:
- Model: 318 MB → 71 MB; one 4 s step 0.55 s → 0.10 s (laptop, 2 cores); about a third less memory.
- The model is read in place from the app on 64-bit phones (no 71 MB copy, no wait on first use).
- The app download is split by phone type: 109 MB instead of 135 MB.
- The book opens about 3× faster (6.0 s → 1.8 s on a simulated slow phone) with less than half the screen elements; the search indexes are built only when listening starts.
- **Not yet confirmed on a real phone.**

## Install the Android app

1. On your phone, open **https://github.com/PetermHanna/Coptic-AI-Reader/releases/tag/app-latest** and download **CopticReader.apk** (about 110 MB, mostly the Coptic AI). Only if Android says the app is not compatible (old 32-bit phones), use **CopticReader-32bit.apk**.
2. Open the download. Android asks to allow installing from this source: allow it, then **Install**. New versions install over the old one.
3. Open **Coptic Reader**, pick the book in ⚙ (or a section in ☰), set **The priest is speaking** to the language, and tap **Listen**:
   - **Coptic (sound AI)**: the AI inside the app follows the Coptic text by sound, without internet.
   - **Arabic / Deutsch / English**: Android's own speech recognizer follows the words.

Every push rebuilds the app (`.github/workflows/android.yml`) and replaces the release.

**How the app is built** (`android/`): a native Kotlin app. Its screen is the same three-column book view (`index.html`, `src/`), bundled inside the app. Native parts: `CopticListener.kt` (microphone → last 4 s → `Fbank.kt` features → ZIPA via ONNX Runtime → sounds → `src/sounds.js`), `WordListener.kt` (Android speech recognizer) and `Breadcrumbs.kt` (if the app ever dies, the next start says where). The model is fetched and converted by `tools/export_model.py` (pinned version, checked by SHA-256); it is not in git.

**Model licence:** ZIPA small (`anyspeech/zipa-small-crctc-ns-700k`, Zhu et al. 2025) is CC BY-NC-SA 4.0: free for non-commercial use with credit. This app is free and non-commercial.

## Cost: free

- **Speech recognition**: the browser's built-in Web Speech API (Chrome, Edge, Safari, Android, iPhone). No API key, no server, no fees.
- **Matching**: small JavaScript files (`src/matcher.js`, `src/sounds.js`) that run on the phone itself.
- **Coptic AI**: the ZIPA model runs inside the Android app, on the phone. No AI service is called.
- **Hosting**: plain static files. Free on GitHub Pages, Netlify or Cloudflare Pages.

## How it works

1. The phone's speech recognizer turns what the priest or deacon says into text.
2. The matcher compares the last ~8 words against every column of the book, using fuzzy letter-trigram matching. This tolerates misheard words, missing Arabic diacritics and spelling differences.
3. Text just ahead of the current position gets a bonus, so repeated prayers (e.g. the Trisagion's "Holy God, Holy Mighty…") move forward instead of jumping back.
4. **Coptic trick**: no speech recognizer understands Coptic. But if the service language is set to *Arabic / Coptic*, the Arabic recognizer writes Coptic *sounds* in Arabic letters. Those get matched against the book's "قبطي معرب" (Coptic in Arabic letters) column. The English recognizer does the same with the "Coptic in English letters" column.

## Run it

```bash
npm start        # serves on http://localhost:8080
npm test         # matcher tests
cd android && ./gradlew testReleaseUnitTest assembleRelease   # Android app (needs android/model, see tools/export_model.py)
```

The microphone only works on `https://` or `localhost`. To test without speaking, open ⚙ → "Try it without a service".

## Adding prayer books

A book is one JSON file (see `tests/fixtures/sample.json`):

```json
{
  "title": "...",
  "languages": { "en": "English", "de": "Deutsch", "cop": "Coptic", "cop_ar": "قبطي معرب", "ar": "عربي" },
  "roles": { "priest": { "en": "Priest", "de": "Priester", "ar": "الكاهن" } },
  "paragraphs": [
    { "id": "lp-1", "role": "priest", "section": { "en": "heading", "de": "Überschrift" },
      "text": { "en": "...", "de": "...", "cop": "...", "cop_ar": "...", "ar": "..." } }
  ]
}
```

Load your own book with **"Open another book…"** in ⚙. Including the `cop_ar` / `cop_lat` transliteration columns is what makes Coptic parts trackable.

## Known limits and next steps

- Firefox has no built-in speech recognition.
- Chrome's free recognizer sends audio to Google's servers. Safari on iOS can recognize speech on the device.
- Fully offline option for later: run the open-source Whisper model inside the browser with `transformers.js` (still free, but a ~40–150 MB download and slower on old phones).
- Content: the Agbya and German texts still need converting (see above). Check that you have permission to use each translation.
