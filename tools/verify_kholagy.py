"""Check the converted Kholagy against an independent reading of the source PDF.

tools/kholagy_pdf.py reads the PDF with PyMuPDF. This script reads it again with
pdfminer.six (a separate PDF library with its own font decoding) and compares, page
by page and language by language, the words each reading finds. Both sides get the
same normalisation (the Coptic font map, Arabic ligatures and tatweel), so only
extraction errors show: a lost, doubled, garbled or misplaced word.

Usage: python tools/verify_kholagy.py euchologion.pdf report.txt"""
import collections
import re
import sys
import unicodedata

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LAParams

sys.path.insert(0, 'tools')
from kholagy_pdf import convert, coptic  # noqa: E402


def norm_ar(w):
    w = w.replace('\x95', '\u0644\u0645\u062c').replace('\x9d', '\u0646\u0647')
    w = w.replace('É', '\u0628\u0647').replace('°', '\u062a\u0647')
    w = re.sub('[\u0627\ufe8d]\\s*\ufdf2', '\ufdf2', w)
    w = unicodedata.normalize('NFKC', w).replace('\u0640', '')
    return re.sub(r'[^\u0621-\u064a\u0660-\u0669\u0671-\u06d3]', '', w)


def norm_en(w):
    return re.sub(r"[^a-z0-9']", '', w.lower().replace('’', "'").replace('´', "'").replace('‘', '`'))


def norm_cop(w):
    return re.sub(r'[^\u2c80-\u2cff\u03e2-\u03ef\u0300\u0305]', '', w)


NORM = {'en': norm_en, 'cop': norm_cop, 'ar': norm_ar}


def bag(texts, lang):
    out = collections.Counter()
    for t in texts:
        for w in t.split():
            w = NORM[lang](w)
            if w:
                out[w] += 1
    return out


def chars_of(layout):
    if isinstance(layout, LTChar):
        yield layout
    elif hasattr(layout, '__iter__'):
        for o in layout:
            yield from chars_of(o)


def lang_of(c, top):
    font = c.fontname.split('+')[-1]
    size = round(c.size, 1)
    if 'Athanasius' in font:
        return 'en' if c.x0 < 238 and c.get_text() in '’‘“”‚\'"' else 'cop'
    if round(c.size, 1) < 13 and (top < 40 or top > 735):  # running header, page number
        return None
    if 'Arabic' in font or 'Tahoma' in font:
        return 'ar'
    if 'Garamond' in font and 'Bold' not in font and 'Italic' not in font and size in (14.4, 18.0, 21.8):
        return None                                 # section heading (stored as a title)
    return 'en'


def pdfminer_page(page):
    """Words per language from pdfminer characters, lines rebuilt from positions."""
    groups = collections.defaultdict(list)
    for c in chars_of(page):
        top = page.height - c.y1
        lang = lang_of(c, top)
        nf = unicodedata.normalize('NFKC', c.get_text()).strip()
        if lang == 'ar' and nf and all(unicodedata.category(x) == 'Mn' for x in nf):
            continue      # vowel marks are not compared (the app leaves them out)
        if lang:
            groups[(lang, round((page.height - c.y0) / 3))].append(c)
    out = collections.defaultdict(list)
    for (lang, _), cs in groups.items():
        cs.sort(key=lambda c: -(c.x0 + c.x1) if lang == 'ar' else (c.x0 + c.x1))
        # a P / D / C speaker letter stands alone in the margin, apart from the line's first word
        ink = [c for c in cs if c.get_text().strip()] if lang == 'en' else []
        if ink and ink[0].x0 < 46 and 'Bold' in ink[0].fontname and ink[0].get_text() in 'PDCR+p' \
                and (len(ink) == 1 or ink[1].x0 - ink[0].x1 > 4):
            cs = [c for c in cs if c is not ink[0]]
        text, prev = '', None
        for c in cs:
            t = c.get_text()
            if lang != 'ar' and prev is not None and c.x0 - prev > 2.5 and not text.endswith(' '):
                text += ' '
            text += t
            prev = c.x1
        out[lang].append(coptic(text) if lang == 'cop' else text)
    return out


def letters(bag_):
    return ''.join(sorted(''.join(w * n for w, n in bag_.items())))


def main(pdf, report_path, first_page=11):
    trace = {}
    convert(pdf, trace=trace)
    totals, detail = collections.Counter(), []
    bad = collections.defaultdict(list)
    for i, page in enumerate(extract_pages(pdf, laparams=LAParams()), start=1):
        if i < first_page:
            continue
        ref = pdfminer_page(page)
        for lang in ('en', 'cop', 'ar'):
            ours, theirs = bag(trace.get(i, {}).get(lang, []), lang), bag(ref.get(lang, []), lang)
            missing, extra = theirs - ours, ours - theirs
            totals[lang] += sum(theirs.values())
            totals[lang + '_miss'] += sum(missing.values())
            totals[lang + '_extra'] += sum(extra.values())
            if missing or extra:
                bad[lang].append(i)
                detail.append(f'page {i} {lang}: only in PDF {dict(missing)} | only in app {dict(extra)}')
    # Arabic: sort each page's differences into kinds, so what needs a person stands out
    kinds, review = collections.Counter(), []
    for line in detail:
        m = re.match(r'page (\d+) ar: only in PDF (\{.*?\}) \| only in app (\{.*\})$', line)
        if not m:
            continue
        theirs, ours = eval(m.group(2)), eval(m.group(3))
        lig = re.compile('لمج|نه')
        if all(lig.search(w) for w in ours) and len(theirs) == len(ours):
            kinds['ligature words the second reader cannot decode (app correct)'] += 1
        elif letters(theirs) == letters(ours):
            kinds['same letters, different word spacing (checked: app follows the print)'] += 1
        elif letters(theirs) == letters({lig.sub('', w, count=1): n for w, n in ours.items()}):
            kinds['ligature words plus word spacing (checked: app follows the print)'] += 1
        else:
            kinds['needs a look'] += 1
            review.append(line)
    summary = [f'{lang}: {totals[lang]} words; differences: {totals[lang + "_miss"]} missing, '
               f'{totals[lang + "_extra"]} extra ({(totals[lang + "_miss"] + totals[lang + "_extra"]) / max(totals[lang], 1):.3%}); '
               f'pages affected: {len(bad[lang])}' for lang in ('en', 'cop', 'ar')]
    summary += [f'  Arabic pages, {k}: {n}' for k, n in kinds.most_common()]
    with open(report_path, 'w', encoding='utf8') as f:
        f.write('\n'.join(summary) + '\n\nArabic pages that need a look:\n' + '\n'.join(review)
                + '\n\nAll differences:\n' + '\n'.join(detail))
    print('\n'.join(summary))


if __name__ == '__main__':
    main(*sys.argv[1:])
