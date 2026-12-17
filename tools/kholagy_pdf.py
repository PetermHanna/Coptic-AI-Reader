"""Convert "The Holy Euchologion (Contemporary English Version)" (Coptic Orthodox
Diocese of the Midlands, UK; reproduced by permission of copticbook.net) from
its PDF into an app book: one row per stanza, English | Coptic | Arabic.

The PDF lays out three columns. Coptic uses the legacy "Athanasius" font
(Latin letters drawn as Coptic), converted here to Unicode Coptic. Arabic is
rebuilt from glyph positions (right to left), because the PDF stores some
Arabic runs out of order. Lines where an Arabic glyph could not be read are
listed for checking (never guessed).

Usage: python tools/kholagy_pdf.py euchologion.pdf books/kholagy.json [review.txt]"""
import json
import re
import sys
import unicodedata

import pymupdf

# ---- legacy Athanasius font -> Unicode Coptic (verified against tasbeha.org) ----
LOWER = dict(zip('abgdezhqiklm[noprctuvxyw]f\'\\jsy;', 'ⲁⲃⲅⲇⲉⲍⲏⲑⲓⲕⲗⲙⲝⲛⲟⲡⲣⲥⲧⲩⲫⲭⲯⲱϣϥϧϩϫϭⲯϯ'))
UPPER = dict(zip('ABGDEZHQIKLM{NOPRCTUVXYW}F"|JS:', 'ⲀⲂⲄⲆⲈⲌⲎⲐⲒⲔⲖⲘⲜⲚⲞⲠⲢⲤⲦⲨⲪⲬⲮⲰϢϤϦϨϪϬϮ'))
GRAVE, OVER = '̀', '̅'
# Characters of the font that print nothing (checked against the page images).
INVISIBLE = set('’‘“”‚»')
LITERAL = '\x00'      # marks the next character as not in the Coptic font


def coptic(raw):
    out = []          # list of [letter, marks]
    jinkim = False
    literal = False
    for ch in raw:
        if literal or ch == LITERAL:   # punctuation set in the English font: keep as is
            if ch != LITERAL:
                out.append([ch, ''])
            literal = ch == LITERAL
            continue
        if ch in INVISIBLE:            # font positioning characters, not printed
            continue
        if ch == '#':                  # printed as a cross
            out.append(['✠', ''])
            continue
        if ch in '`~':                 # jinkim on the next letter
            jinkim = True
            continue
        if ch == '/' and out:          # overline on the previous letter (abbreviations)
            out[-1][1] += OVER
            continue
        if ch == '?':                  # overline on the two previous letters (Ⲓⲏ̅ⲥ̅, Ⲡⲭ̅ⲥ̅)
            for item in [o for o in out if o[0].strip()][-2:]:
                item[1] += OVER
            continue
        if ch == '_':                  # "Lord" abbreviation: Ⲡ + ⲟ̅ⲥ̅
            out += [['ⲟ', OVER], ['ⲥ', OVER]]
            continue
        if ch == '>':                  # Coptic verse colon
            out.append([':', ''])
            continue
        letter = LOWER.get(ch) or UPPER.get(ch)
        if letter:
            out.append([letter, GRAVE if jinkim else ''])
            jinkim = False
        else:
            out.append([ch, ''])
            if not ch.isspace():
                jinkim = False
    return re.sub(r'\s+', ' ', ''.join(a + b for a, b in out)).strip()


# ---- Arabic: rebuild from glyph positions, normalise presentation forms ----
MIRROR = str.maketrans('()[]{}<>«»', ')(][}{><»«')

def arabic(chars):
    """chars: list of (x_center, x0, x1, c). Returns (text, suspicious_gap)."""
    # Visual right-to-left = logical order, normally by glyph centre. Two quirks:
    # - in some lines every glyph box is drawn far too wide (an alef ~10 pt instead
    #   of ~3), so centres mislead; there neighbouring boxes overlap by several
    #   points, and glyphs sort by their start (left edge), where the PDF puts them;
    # - a few spaces are as wide as the whole word after them (normal ~4.4 pt);
    #   those sort by their right edge.
    glyphs = sorted([t for t in chars if t[3].strip()], key=lambda t: -t[1])
    overlaps = sorted(glyphs[i + 1][2] - glyphs[i][1] for i in range(len(glyphs) - 1))
    wide_boxes = bool(overlaps) and overlaps[len(overlaps) // 2] > 3

    def key(t):
        xc, x0, x1, c = t[:4]
        if wide_boxes:                       # every box (spaces too) is too wide
            return -x0
        if not c.strip() and x1 - x0 > 8:    # a word-wide space in a normal line
            return -(x1 - 0.001)
        return -xc
    # Vowel marks (tashkeel): the PDF does not record which letter they belong to
    # (neither their position nor their storage order is reliable; checked against
    # the printed pages), so they are left out rather than put on the wrong letter.
    # Every letter is kept exactly as printed.
    def is_mark(t):
        nf = unicodedata.normalize('NFKC', t[3]).strip()
        return bool(nf) and all(unicodedata.category(x) == 'Mn' for x in nf)
    chars = sorted([t for t in chars if not is_mark(t)], key=key)
    # A space between two letters that touch on the page (no visible gap) is an
    # artifact stored inside a word (e.g. "نؤمن", "فوجدت" print as one word).
    if not wide_boxes:
        kept = []
        for i, t in enumerate(chars):
            if not t[3].strip() and t[2] - t[1] <= 8 and 0 < i < len(chars) - 1:
                right, left = chars[i - 1], chars[i + 1]
                if right[3].strip() and left[3].strip() and right[1] - left[2] < 1.0:
                    continue
            kept.append(t)
        chars = kept
    # Glyphs are in visual order. Brackets are drawn as they look, so in logical
    # (right-to-left) text they are mirrored, as Unicode expects: the "(" seen at the
    # left end of "(يثبتهم)" is the closing one. A run in the English font with
    # letters or digits ("(x3)") reads left to right inside the line, unmirrored.
    runs = []
    for t in chars:
        if runs and len(t) > 4 and t[4] and len(runs[-1][-1]) > 4 and runs[-1][-1][4]:
            runs[-1].append(t)
        else:
            runs.append([t])
    out = []
    for run in runs:
        if len(run[0]) > 4 and run[0][4] and any(t[3].isalnum() for t in run):
            out += run[::-1]
        else:
            out += [t[:3] + (t[3].translate(MIRROR),) + t[4:] for t in run]
    chars = out
    text, gap = '', False
    prev_x0 = None
    for xc, x0, x1, c, *_ in chars:
        if prev_x0 is not None and c.strip() and prev_x0 - x1 > 6 and not text.endswith(' ') \
                and not wide_boxes:
            text += ' '              # a word space with no space character (checked: 7 places)
        text += c
        if c.strip():
            prev_x0 = x0
    # Two ligature glyphs have no Unicode in the PDF; each is always the same
    # letters (checked on every occurrence): 0x95 = "لمج" (المجد، المجيد، المجتمعين…),
    # 0x9d = "نه" (لأنها، الأنهار، إنها…).
    # Two more come out as Latin-1 letters: 'É' = "به" (قلوبهم، بهذا…), '°' = "ته" (بيوتهم، تهليل…).
    text = text.replace('\x95', 'لمج').replace('\x9d', 'نه').replace('É', 'به').replace('°', 'ته')
    # The PDF writes "الله" as alef + the Allah glyph, which already has its alef.
    # Only an alef directly against the glyph: across a space it ends the word before.
    text = re.sub('[اﺍ]ﷲ', 'ﷲ', text)
    text = unicodedata.normalize('NFKC', text).replace('ـ', '')  # drop tatweel
    text = re.sub('[\u064b-\u0652\u0670]', '', text)   # marks inside ligature glyphs
    if re.search('[^\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff0-9 .,:;!?()"/«»-]', re.sub(r'x\d', '', text)):
        gap = True
    return re.sub(r'\s+', ' ', text).strip(), gap


def span_text_is_quotes(span):
    return all(c['c'] in '’‘“”‚\'"' or not c['c'].strip() for c in span['chars'])


def classify(span, x, y):
    f, size, italic = span['font'].split('+')[-1], span['size'], bool(span['flags'] & 2)
    if 'Athanasius' in f:
        # apostrophes/quotes of English words are sometimes set in the Coptic font
        if x < 238 and span_text_is_quotes(span):
            return 'en'
        return 'cop'
    if size < 13 and y < 40 and (italic or 'Tahoma' in f):
        return 'header'     # running header; on some pages its second half is set in Tahoma
    if 'Arabic' in f or 'Tahoma' in f:
        return 'ar'
    if size < 13 and y > 735:
        return 'pageno'
    # a repeat count ("2" = twice) in the Arabic column is set in the English font
    if x > 380 and ''.join(c['c'] for c in span['chars']).strip().isdigit():
        return 'ar'
    # role letters (P, D, C) stand alone in the margin; whole bold English lines also start there
    if x < 46 and 'Bold' in f and len(''.join(c['c'] for c in span['chars']).strip()) <= 1 \
            and span['bbox'][2] < 53:
        return 'role'
    if italic and size > 13:
        return 'rubric'
    if not italic and 'Bold' not in f and size > 13.5 and 'Garamond' in f and size in (14.4, 18.0, 21.8) or (not italic and 'Bold' not in f and round(size, 1) in (14.4, 18.0, 21.8)):
        return 'heading'
    return 'en'


SMALL_WORDS = {'a', 'an', 'and', 'at', 'by', 'for', 'from', 'in', 'into', 'of', 'on', 'or', 'the', 'to', 'with'}


def heading_case(text):
    """Headings are printed in small caps: "PRAYER OF THE FRACTION" -> "Prayer of the Fraction"."""
    words = re.sub(r'\s+', ' ', text).strip().title().split(' ')
    return ' '.join(w.lower() if i and w.lower() in SMALL_WORDS else w for i, w in enumerate(words))


ROLES = {'P': 'priest', 'D': 'deacon', 'C': 'people', 'R': 'reader'}
SPEAKERS = {'priest': 'priest', 'deacon': 'deacon', 'congregation': 'people', 'people': 'people',
            'reader': 'reader'}
SPEAKS = re.compile(r'\b(says?|saying|continues?|responds?|chants?|prays?|reads?|sings?|answers?)\b', re.I)
# a role word as the subject of a verb: "the priest says", "the congregation then continue",
# "the priest, who puts…"; not an object as in "he signs the congregation and continues"
SUBJECT = re.compile(r'\b(priest|deacon|congregation|people|reader)s?\b(?=,? who\b|\s+(?:then\s+|also\s+)?'
                     r'(?:\w+s|say|continue|respond|chant|pray|read|sing|answer|stand|bow|may|should)\b)', re.I)


def speaker_in(rubric):
    """Who speaks next, from an instruction: "The priest starts to break the Body… he says"
    -> priest; "The deacon presents the censer to the priest, who… while saying" -> priest;
    a bare "Congregation" -> people. None if the instruction does not say."""
    if re.fullmatch(r'\s*(priest|deacon|congregation|people|reader)\s*:?\s*', rubric, re.I):
        return SPEAKERS[rubric.strip(' :').lower()]
    verbs = list(SPEAKS.finditer(rubric))
    if not verbs:
        return None
    before = [w for w in SUBJECT.finditer(rubric) if w.start() < verbs[-1].start()]
    return SPEAKERS[before[-1].group(1).lower()] if before else None


def join_line(text, line, lang):
    """Add a printed line to a row. An English compound broken at the end of a line
    ("Only-" / "Begotten") is joined without a space; "goodness- that" inside a line
    stays as printed."""
    if lang == 'en' and re.search(r'[A-Za-z]-$', text) and re.match(r'[A-Za-z]', line):
        return text + line
    return (text + ' ' + line).strip()

# Lines the PDF itself gets wrong, corrected from the same book (checked by eye).
# (page, regex on the extracted Arabic line, replacement, reason). None needed at present:
# the one candidate (page 176) turned out to be a running header, now kept out of the text.
CORRECTIONS = []


ARABIC_SCRIPT = re.compile('[\u0600-\u06ff\ufb50-\ufdff\ufe70-\ufeff]')
STRAY = re.compile(r'^[\s.,:;!?"“”‘’()\[\]…\d-]*(x\d+)?[\s.,:;!?"“”‘’()\[\]…\d-]*$')


def lines_of(page):
    """Group characters into lines per class: list of dict(cls, y, x0, text, gap)."""
    groups = {}
    order = []   # storage order of characters in the PDF
    strays = []  # punctuation (and "x3") set in the English font
    for b in page.get_text('rawdict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                font = s['font'].split('+')[-1]
                latin = not any(k in font for k in ('Athanasius', 'Arabic', 'Tahoma'))
                stray = latin and STRAY.match(''.join(c['c'] for c in s['chars']))
                for ch in s['chars']:
                    x0, y0, x1, y1 = ch['bbox']
                    y = ch['origin'][1]
                    cls = classify(s, x0, y)
                    t = ((x0 + x1) / 2, x0, x1, ch['c'], y, len(order), latin)
                    if stray and cls in ('en', 'heading', 'rubric'):
                        strays.append((cls, t))
                    else:
                        groups.setdefault(cls, []).append(t)
                    order.append(1)
    # Such marks belong to the text they stand next to on the line: "ضابط الكل(x3)",
    # "الديان،" ليس" or a full stop after Coptic are part of the Arabic or Coptic, the
    # ")" of "(PALM SUNDAY)" is part of the heading.
    for cls, t in strays:
        near = [(max(o[1] - t[2], t[1] - o[2]), k) for k in ('en', 'cop', 'ar', 'heading')
                for o in groups.get(k, []) if o[3].strip() and abs(o[4] - t[4]) <= 5]
        groups.setdefault(min(near)[1] if near else cls, []).append(t)
    # Lines: characters of one class whose baselines are within 3 pt of each other.
    # (Clustering, not fixed bands: a band edge could split a word in two.)
    clustered = []
    for cls, chars in groups.items():
        chars.sort(key=lambda c: c[4])
        line = [chars[0]]
        for c in chars[1:]:
            if c[4] - line[-1][4] > 3:
                clustered.append((cls, line))
                line = []
            line.append(c)
        clustered.append((cls, line))
    out = []
    for cls, chars in clustered:
        y = min(c[4] for c in chars)
        x0 = min(c[1] for c in chars if c[3].strip()) if any(c[3].strip() for c in chars) else 0
        if cls == 'header':
            # some running headers add the section's Arabic title; the English half names it
            chars = [c for c in chars if not ARABIC_SCRIPT.match(c[3])] or [(0, 0, 0, ' ', y, 0, True)]
        if cls == 'ar':
            text, gap = arabic([c[:4] + c[6:7] for c in sorted(chars, key=lambda c: c[5])])
        else:
            chars.sort(key=lambda c: c[0])
            raw = ''
            prev = None
            for xc, a, bx, c, _, _, latin in chars:
                if prev is not None and a - prev > 2.5 and not raw.endswith(' ') and c != ' ':
                    raw += ' '                       # justified text: gaps are spaces
                raw += LITERAL + c if cls == 'cop' and latin else c
                prev = bx
            if cls == 'cop':
                text = coptic(raw)
            else:
                # the book types apostrophes as an acute accent: judgment´s -> judgment’s, Moses´ -> Moses’
                text = re.sub(r'(?<=\w)´', '’', re.sub(r'\s+', ' ', raw).strip())
                text = re.sub(r'`(?=\w)', '‘', text)      # and an opening quote as a grave accent
            gap = False
        if text:
            out.append(dict(cls=cls, y=y, x0=x0, text=text, gap=gap))
    return sorted(out, key=lambda d: (d['y'], d['x0']))


def convert(pdf, first_page=11, trace=None):
    """trace: optional dict filled with {page: {lang: [text, ...]}} for verification."""
    doc = pymupdf.open(pdf)
    rows, review = [], []
    row = None
    pending_section, header, last_header, group = None, None, None, ''
    pending_role = None
    for pno in range(first_page - 1, len(doc)):
        lines = lines_of(doc[pno])
        # running header: "Liturgy of Saint Basil – The Prayer of Preparation"
        for ln in lines:
            if ln['cls'] == 'header':
                header = re.sub(r'\s*[–-]\s*$', '', ln['text'])
        # headings on the page (small caps split into big + small letters on one line)
        heads = {}
        for ln in lines:
            if ln['cls'] == 'heading':
                heads.setdefault(round(ln['y'] / 4), []).append(ln)
        heading_lines = sorted(
            (min(l['y'] for l in g), ' '.join(l['text'] for l in sorted(g, key=lambda l: l['x0'])))
            for g in heads.values())
        merged = []          # a heading printed over two lines is one title
        for y, t in heading_lines:
            if merged and y - merged[-1][2] < 26:
                merged[-1] = (merged[-1][0], merged[-1][1] + ' ' + t, y)
            else:
                merged.append((y, t, y))
        heading_lines = [(y, t) for y, t, _ in merged]
        # The running header names the part of the book ("Fractions – 6 – Fraction for
        # Palm Sunday"): its first part groups the contents; the rest is a section title
        # where the page has no heading of its own.
        if header and header != last_header:
            if not heading_lines:
                pending_section = pending_section or header.split(' – ', 1)[-1].lstrip('– ')
            last_header = header
        part = header.split(' – ', 1)[0] if header else ''
        if part and not part.startswith('–'):   # one header lacks its first part
            group = part

        def new_row(kind, y):
            nonlocal row, pending_section, pending_role
            row = {'id': f'k{len(rows) + 1}', 'text': {}, '_y': y, '_page': pno + 1}
            if kind == 'rubric':
                row['kind'] = 'rubric'
            if pending_section:
                row['section'] = {'en': pending_section, 'path': group}
                pending_section = None
            if pending_role and kind != 'rubric':
                row['role'] = pending_role
            rows.append(row)

        anchors = []  # (y, kind) where a new row starts
        for ln in lines:
            if ln['cls'] == 'en' and 62 < ln['x0'] < 90:
                anchors.append((ln['y'], 'stanza'))
            elif ln['cls'] == 'cop' and 252 < ln['x0'] < 275:
                anchors.append((ln['y'], 'stanza'))
        events = sorted(
            [(y, 'heading', t) for y, t in heading_lines] +
            [(ln['y'], 'role', ln['text']) for ln in lines if ln['cls'] == 'role'] +
            [(y, 'anchor', None) for y, _ in anchors] +
            [(ln['y'], 'line', ln) for ln in lines if ln['cls'] in ('en', 'cop', 'ar', 'rubric')],
            key=lambda e: (e[0], {'heading': 0, 'role': 1, 'anchor': 2, 'line': 3}[e[1]]))
        last_anchor_y = -99
        for y, kind, val in events:
            if kind == 'heading':
                pending_section = heading_case(val)
                row = None
                pending_role = None    # a new part: the speaker is named again (letter or instruction)
            elif kind == 'role':
                letter = val.strip()[:1].upper()     # one 'p' on page 257 is a typo for P
                if letter in ROLES:
                    pending_role = ROLES[letter]
            elif kind == 'anchor':
                # A stanza's first Arabic line can sit a little above its English and
                # Coptic start; it opened a row of its own, which this stanza continues.
                lead_ar = row is not None and not row.get('kind') and not row.get('_anchored') \
                    and set(row['text']) == {'ar'} and y - row['_y'] < 30
                if y - last_anchor_y > 6 and not lead_ar:   # English and Coptic starts of one stanza
                    new_row('stanza', y)
                row['_anchored'] = True
                last_anchor_y = y
            else:
                ln = val
                if ln['cls'] == 'rubric':
                    if not row or row.get('kind') != 'rubric' or y - row['_y'] > 40:
                        new_row('rubric', y)
                    row['_y'] = y
                    row['text']['en'] = join_line(row['text'].get('en', ''), ln['text'], 'en')
                    pending_role = speaker_in(row['text']['en']) or pending_role
                    if trace is not None:
                        trace.setdefault(pno + 1, {}).setdefault('en', []).append(ln['text'])
                    continue
                if row is None or row.get('kind') == 'rubric':
                    new_row('stanza', y)
                key = ln['cls']
                text = ln['text']
                for page, pattern, fixed, why in CORRECTIONS:
                    if page == pno + 1 and key == 'ar' and re.search(pattern, text):
                        text = fixed
                        row['corrected'] = why
                        ln = dict(ln, gap=False)
                row['text'][key] = join_line(row['text'].get(key, ''), text, key)
                if trace is not None:
                    trace.setdefault(pno + 1, {}).setdefault(key, []).append(ln['text'])
                if ln['gap']:
                    row['check'] = True
    # the first section comes before the first running header
    first_group = next((r['section']['path'] for r in rows if r.get('section', {}).get('path')), '')
    for r in rows:
        if 'section' in r and not r['section']['path']:
            r['section']['path'] = first_group
    book_rows = []
    for r in rows:
        if not r['text']:
            continue
        r['text'] = {k: re.sub(r'\s+', ' ', v).strip() for k, v in r['text'].items()}
        if r.get('check'):
            review.append(f"page {r['_page']} {r['id']}: {r['text'].get('ar', '')}")
        r['page'] = r.pop('_page')
        r.pop('_y', None)
        r.pop('_anchored', None)
        book_rows.append(r)
    return book_rows, review


def main(pdf, out, review_path=None):
    rows, review = convert(pdf)
    book = {
        'title': 'Kholagi',
        'source': 'The Holy Euchologion (Contemporary English Version), Coptic Orthodox Diocese of the '
                  'Midlands, UK (ukmidcopts.org); reproduced by permission of Ihab Fanous (copticbook.net). '
                  'Converted from the PDF and checked word by word against a second PDF reader. Arabic is '
                  'given without vowel marks (tashkeel), which the PDF does not place reliably. Rows marked '
                  '"check" have an Arabic glyph that could not be read; rows with "corrected" fix a misprint '
                  'in the PDF and say from where.',
        'languages': {'en': 'English', 'cop': 'Ⲙⲉⲧⲣⲉⲙⲛ̀ⲭⲏⲙⲓ', 'ar': 'عربي'},
        'roles': {'priest': {'en': 'Priest', 'de': 'Priester', 'ar': 'الكاهن', 'cop': 'Ⲡⲓⲟⲩⲏⲃ'},
                  'deacon': {'en': 'Deacon', 'de': 'Diakon', 'ar': 'الشماس', 'cop': 'Ⲡⲓⲇⲓⲁⲕⲱⲛ'},
                  'people': {'en': 'People', 'de': 'Gemeinde', 'ar': 'الشعب', 'cop': 'Ⲡⲓⲗⲁⲟⲥ'},
                  'reader': {'en': 'Reader', 'de': 'Leser', 'ar': 'القارئ', 'cop': 'Ⲡⲓⲁⲛⲁⲅⲛⲱⲥⲧⲏⲥ'}},
        'paragraphs': rows,
    }
    with open(out, 'w', encoding='utf8') as f:
        json.dump(book, f, ensure_ascii=False, separators=(',', ':'))
    if review_path:
        with open(review_path, 'w', encoding='utf8') as f:
            f.write('\n'.join(review))
    n = len(rows)
    has = lambda k: sum(1 for r in rows if k in r['text'])
    print(f'{n} rows ({sum(1 for r in rows if r.get("kind") == "rubric")} rubrics), '
          f'en {has("en")}, cop {has("cop")}, ar {has("ar")}, with role {sum(1 for r in rows if "role" in r)}, '
          f'sections {sum(1 for r in rows if "section" in r)}, Arabic to check {len(review)}')


if __name__ == '__main__':
    main(*sys.argv[1:])
