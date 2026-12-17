# Kholagi text check

`books/kholagy.json` (shown as **Kholagi** in the app) is converted from *The Holy
Euchologion (Contemporary English Version)*, Coptic Orthodox Diocese of the Midlands,
UK (ukmidcopts.org), pages 11–560, by `tools/kholagy_pdf.py`.

To make sure the app shows exactly what the book prints, `tools/verify_kholagy.py`
reads the same PDF a second time with a different PDF library (pdfminer.six, with its
own font decoding and its own way of rebuilding lines) and compares, page by page and
language by language, every word the two readings find.

```
python tools/kholagy_pdf.py   euchologion.pdf books/kholagy.json
python tools/verify_kholagy.py euchologion.pdf report.txt
```

## Result

| Language | Words compared | Differences | What they are |
|---|---|---|---|
| English | 76,554 | 11 words on 4 pages | none in the app's text, see below |
| Coptic | 38,548 | **0** | |
| Arabic | 38,664 | 779 words on 210 pages | all sorted below; none is a wrong word in the app |

English, the 4 pages:
- p. 240 and p. 318: the second reader runs words together ("transfiguredonmounttabor",
  "lions '"); the app's spacing is the printed one.
- p. 349 and p. 453: a repeat count ("2", "(x3)") printed in the Arabic column in the
  English font; the second reader counts it as English, the app keeps it with the Arabic.

Arabic, the 210 pages:
- 128 pages: words with a ligature glyph the second reader cannot decode (it reads
  "المجد" as "ال د"); the app decodes them.
- 51 pages: the same letters with different word breaks; each was checked against the
  printed page and the app follows the print.
- 31 pages: both of the above.
- 0 pages need a person to look.

Every difference is listed in [kholagy-verification-details.txt](kholagy-verification-details.txt).

## What the check found and fixed in the converter

These were real errors in the earlier version of the book in the app:

- **English lines in bold lost their first letters** in the Fractions (pp. 500–540):
  "dgement" for "judgement", "orerunner" for "Forerunner", "By Myself have sworn" for
  "By Myself I have sworn". The margin rule for the speaker letters (P, D, C) took them.
- **Full stops, quotes and "(x3)" from the Arabic column** were put into the English
  ("the little . children", "Christ is risen. ."). They are now kept with their column.
- **The running header of p. 176** (partly in Arabic) was read as a line of prayer. It
  had been "corrected" as a misprint; it is now left out, like every running header.
- **Two more Arabic ligatures**: "É" is "به" (قلوبهم، بهذا) and "°" is "ته" (بيوتهم، تهليل),
  in 109 words; both readers had dropped them.
- **Word spaces the PDF draws as a gap** (no space character): "ارحم. نسجد", "وفعل روحك",
  7 places.
- Repeat counts ("2") in the Arabic column were read as section titles.
- A stanza's first Arabic line sometimes sits a little above its English and Coptic
  start; it was put in a row of its own (36 rows). It now joins its stanza.
- **Arabic brackets were reversed** on screen ("يثبتهم( على كرسيه )"): the PDF draws each
  bracket as it looks, and in right-to-left text Unicode mirrors brackets, so they must
  be swapped when the line is rebuilt. Now "(يثبتهم) على كرسيه" as printed; every
  Arabic row's brackets pair up.
- Section titles: a title printed over two lines was cut to its second line
  ("Apostles)"); a page header and the heading under it made two sections. Titles now
  read as printed ("Prayer of the Fraction"), and the running header ("Liturgy of Saint
  Basil", "Fractions"…) groups them in the app's contents list.
- **Words broken at the end of a printed line** were joined with a space ("Only- Begotten",
  "life- giving", 68 places); now "Only-Begotten". Two dashes the book prints inside a
  line ("goodness- that", "purity- we") stay as printed.
- **Speakers.** The book names the speaker with a margin letter (P, D, C) where it
  changes, or in an instruction ("The priest starts to break the Body… he says"). The
  converter used only the letters and carried the last one on, across sections, so the
  Prayer of the Fraction was labelled "People". It now also reads the speaker from the
  instructions (the one who says, not "he signs the congregation") and does not carry a
  speaker into a new section: where the book does not say, the app shows no label
  rather than a guessed one. Speaker "R" (Reader, before psalms) and a lowercase "p" typo
  for Priest are read.
- Apostrophes typed as accents: "Moses´" is shown as "Moses’", "`Man" as "‘Man".

## What the app shows differently from the print, on purpose

- **Arabic vowel marks (tashkeel) are left out.** The PDF does not record which letter a
  mark belongs to (neither its position nor its order is reliable; checked on the
  printed pages), so a mark would often land on the wrong letter. Every letter is kept.
- Running headers and page numbers are not part of the text; the header names the
  section shown in the app.

## Known limits

- Rows (the lines the app highlights) follow the English and Coptic stanza starts. On a
  few pages the three columns do not line up stanza by stanza (e.g. p. 341, Asomen,
  where the Coptic has an extra verse; and some Arabic stanzas run on into the next).
  One instruction is split in two on p. 236 ("(concluding with" / "Our Father...)").
  Each column's text is complete and in order; only where a row ends can differ.
- 122 rows are English only (pp. 318–348 have "English Short" hymns printed in English
  only), 103 rows are Coptic and Arabic only (pp. 541–560 are printed that way), and 19
  rows are Coptic only (verses printed in Coptic only).
- The PDF is marked "do not allow text extraction" by its publisher (the book itself is
  reproduced by permission of copticbook.net). Before the app is shared further, ask the Diocese of the Midlands (ukmidcopts.org) or copticbook.net
  for permission to use the text in an app, or keep the repository private.
