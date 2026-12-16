"""Render complete, paragraph-mapped English translations in the GateX PDF template.
Source text stays in the user's archive. Coverage checks reject omissions and
duplicate lines. This builder does not summarize, call a model or add research.
"""
from pathlib import Path
from xml.sax.saxutils import escape
import argparse, hashlib, json, os, re, shutil
from datetime import datetime, timezone
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from stock_photo_assets import photo_caption
from frontier_art import front, theme, wordmark
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('GATEX_PDF_OUTPUT', ROOT / 'output/pdf/technology-frontiers'))
TEMP = ROOT / 'tmp/pdfs/technology-frontiers-full-text'
ARCHIVE = next((path for path in [ROOT.parent / 'wechat-official-account-archive/archive',
    ROOT.parents[2] / 'wechat-official-account-archive/archive'] if path.is_dir()), None)
CONTENT = Path(os.environ.get('GATEX_EDITION_CONTENT', ROOT / 'content/technology-frontiers'))
if os.environ.get('GATEX_SOURCE_ARCHIVE'):
    ARCHIVE = Path(os.environ['GATEX_SOURCE_ARCHIVE'])
REVISION = '20261212-editorial-v2'
W, H = 595.276, 841.89
NAVY, BLUE, INK, MUTED, CYAN, LINE = map(HexColor,
    ['#102B36', '#00665D', '#162E34', '#485D62', '#008171', '#B5C2C0'])
def register_fonts():
    roots = [Path(os.environ['GATEX_FONT_DIR'])] if os.environ.get('GATEX_FONT_DIR') else []
    roots += [Path('/System/Library/Fonts/Supplemental'),
        Path('/usr/share/fonts/truetype/liberation2'), Path('/usr/share/fonts/truetype/liberation')]
    for name, candidates in [('GX', ['Arial.ttf', 'LiberationSans-Regular.ttf']),
        ('GXB', ['Arial Bold.ttf', 'LiberationSans-Bold.ttf']),
        ('GXS', ['Times New Roman.ttf', 'LiberationSerif-Regular.ttf']),
        ('GXStrong', ['Times New Roman Bold.ttf', 'LiberationSerif-Bold.ttf']),
        ('GXDisplay', ['Times New Roman Bold.ttf', 'LiberationSerif-Bold.ttf'])]:
        font = next((root / file for root in roots for file in candidates if (root / file).is_file()), None)
        preferred = {'GXS': 'SourceSerif4-Regular.ttf', 'GXStrong': 'SourceSerif4-Semibold.ttf',
                     'GXDisplay': 'SourceSerif4Display-Semibold.ttf'}.get(name)
        if preferred:
            path = ROOT / '.local/frontier-fonts' / preferred
            if path.is_file():
                font = path
        if font is None: raise RuntimeError('Install Liberation fonts or set GATEX_FONT_DIR')
        pdfmetrics.registerFont(TTFont(name, str(font)))

register_fonts()
pdfmetrics.registerFontFamily('GX', normal='GX', bold='GXB')
STYLES = {
    'paragraph': ParagraphStyle('Body', fontName='GXS', fontSize=11.9, leading=17.5,
        textColor=INK, spaceAfter=11, allowWidows=0, allowOrphans=0),
    'heading': ParagraphStyle('Heading', fontName='GXDisplay', fontSize=19, leading=22.5,
        textColor=NAVY, spaceBefore=17, spaceAfter=10, keepWithNext=True),
    'subheading': ParagraphStyle('Subheading', fontName='GXStrong', fontSize=13.6, leading=18.5,
        textColor=BLUE, spaceBefore=10, spaceAfter=8, keepWithNext=True),
    'bullet': ParagraphStyle('Bullet', fontName='GXS', fontSize=11.9, leading=17.5,
        textColor=INK, leftIndent=13, firstLineIndent=-10, spaceAfter=7,
        allowWidows=0, allowOrphans=0),
    'disclaimer': ParagraphStyle('Disclaimer', fontName='GX', fontSize=9.6, leading=13.9,
        textColor=INK, spaceAfter=13, allowWidows=0, allowOrphans=0),
    'legal': ParagraphStyle('LegalTitle', fontName='GXDisplay', fontSize=19, leading=25,
        textColor=INK, spaceAfter=19, keepWithNext=True),
    'observation': ParagraphStyle('Observation', fontName='GXStrong', fontSize=14.2, leading=18.6,
        textColor=NAVY, spaceBefore=11, spaceAfter=8, allowWidows=0, allowOrphans=0),
    'lead': ParagraphStyle('Opening', fontName='GXS', fontSize=14.1, leading=20.3,
        textColor=NAVY, spaceAfter=15, allowWidows=0, allowOrphans=0),
    'note': ParagraphStyle('Note', fontName='GX', fontSize=9, leading=13,
        textColor=MUTED, spaceAfter=17),
}

def plain(text):
    return text.replace('\u2011', '-').replace('\u2013', '-').replace('\u2014', ' - ')

def display_text(text):
    """Keep article wording while omitting raw source URLs from the layout."""
    cleaned = re.sub(r'https?://[^\s<>()\[\]{}]+', '', str(text))
    return re.sub(r'[ \t]{2,}', ' ', cleaned).strip()

def page_art(c, doc, edition, total=None):
    c.saveState()
    if doc.page == 1:
        path = CONTENT / 'covers' / (edition['id'] + '.jpg')
        photograph = None
        if path.is_file() and (edition.get('coverGeneration') or {}).get('provider') != 'native':
            photograph = ImageReader(str(path))
        front(c, edition, W, H, plain(edition['title']), photograph)
    else:
        edge = 54
        c.setFillColor(NAVY)
        wordmark(c, edge, H-43, 16)
        c.setFont('GX', 9)
        c.drawRightString(W-edge, H-42, 'Technology Frontiers')
        c.setStrokeColor(LINE)
        c.setLineWidth(.55)
        c.line(edge, H-56, W-edge, H-56)
        c.line(edge, 52, W-edge, 52)
        c.setFillColor(HexColor(theme(edition)[0][1]))
        c.rect(edge, H-57, 47, 2.4, stroke=0, fill=1)
        c.setFillColor(MUTED)
        c.setFont('GX', 8.6)
        c.drawString(edge, 32, edition['sourceDate'])
        c.drawRightString(W-edge, 32, f'{doc.page:02d}   /   {total:02d}' if total else str(doc.page))
    c.restoreState()


DISCLAIMER_PARAGRAPHS = [
    ('Purpose and scope', 'This publication is provided by GateX for general information and discussion. It is not personal investment, financial, legal, tax, accounting or other professional advice, an investment recommendation, or an offer, solicitation or commitment to buy, sell or underwrite any security, financial instrument, product or service. It does not take account of any reader\'s objectives, financial position, experience, jurisdiction or particular circumstances. Readers should obtain independent professional advice and conduct their own assessment before making decisions.'),
    ('Information, interpretation and timeliness', 'The material reflects the information, opinions and circumstances available to its original author at the stated publication date. Facts, quotations, estimates, descriptions of businesses and market data may be incomplete, disputed, subsequently corrected or out of date. GateX has not independently audited every source, statement or calculation. Reasonable care in translation and presentation does not constitute a warranty of accuracy, completeness, fitness for a particular purpose or continued availability. Differences in language and context may affect interpretation; the original source should be consulted where precision is material. GateX has no general obligation to update this edition or notify readers of later developments.'),
    ('Views, forecasts and illustrations', 'Views expressed belong to the identified authors and quoted speakers and do not necessarily represent GateX, its affiliates, staff or partners. Publication does not imply endorsement of any issuer, product, technology or opinion. Forward-looking statements, forecasts, scenarios, examples and estimates involve assumptions and uncertainty; actual outcomes may differ materially. Past performance, historical relationships and modelled or hypothetical results do not predict future results. References to returns, prices or growth do not constitute a guarantee. Investments may lose value, including the full amount invested; liquidity, currency, leverage, counterparty, market, operational and regulatory conditions can change.'),
    ('Sources, rights and third-party material', 'Third-party names, marks, quotations, links and data remain attributable to their respective owners. Illustrations are editorial visualizations and should not be treated as evidence, actual facilities or representations of a named organization. Permission for this edition does not grant readers a license to reproduce, redistribute, resell, train models on or commercially exploit protected material beyond applicable law or express permission from the relevant rights holder.'),
    ('Use and responsibility', 'Readers remain responsible for how they interpret and use this publication and for compliance with laws and restrictions applicable to them. To the extent permitted by applicable law, GateX and its affiliates do not accept liability for losses arising from reliance on the material or from errors, omissions, service interruptions or third-party content. Nothing in this notice excludes or limits duties or liabilities that cannot lawfully be excluded or limited, and no statement should be read as restricting a reader\'s mandatory statutory rights. Questions, correction requests and rights inquiries may be sent to info@gatex.fund.'),
]

def comparison_table_cells(blocks, index):
    """Recognize the preserved two-column comparison without editing its blocks."""
    if index < 1 or index + 2 >= len(blocks): return None
    if not blocks[index - 1].get('text', '').rstrip().casefold().endswith('table:'): return None
    header, first, second = blocks[index:index + 3]
    if any(block.get('type') != 'paragraph' for block in (header, first, second)): return None
    ranges = [block.get('sourceLines') for block in (header, first, second)]
    if any(not isinstance(bounds, (list, tuple)) or len(bounds) != 2
        or any(type(value) is not int for value in bounds) for bounds in ranges): return None
    if [end - start + 1 for start, end in ranges] != [2, 3, 3]: return None
    if ranges[1][0] != ranges[0][1] + 1 or ranges[2][0] != ranges[1][1] + 1: return None
    columns = header.get('text', '').split(' / ')
    if len(columns) != 2 or not all(cell.strip() for cell in columns): return None
    cells = [['', *(cell.strip() for cell in columns)]]
    for block in (first, second):
        label, colon, values = block.get('text', '').partition(':')
        values = values.split(' / ')
        if not colon or not label.strip() or len(values) != 2 or not all(cell.strip() for cell in values): return None
        cells.append([label.strip(), *(cell.strip() for cell in values)])
    # The article refers to the value trap as bottom-left and persistence as
    # bottom-right: consensus belongs on the horizontal axis in this matrix.
    labels = [' '.join(value.casefold().split()) for value in
        (cells[0][1], cells[0][2], cells[1][0], cells[2][0])]
    if (labels[0] in ('can change', 'can be changed')
        and labels[1] in ('cannot change', 'cannot be changed')
        and labels[2] in ('consensus wrong', 'consensus is wrong')
        and labels[3] in ('consensus right', 'consensus is right')):
        cells = [list(row) for row in zip(*cells)]
    return cells

def comparison_table(cells):
    body_style = ParagraphStyle('ComparisonCell', parent=STYLES['paragraph'], fontSize=10.5,
        leading=14.5, spaceAfter=0, allowWidows=1, allowOrphans=1)
    label_style = ParagraphStyle('ComparisonLabel', parent=body_style, fontName='GXB', fontSize=10,
        leading=14, textColor=NAVY)
    rows = [[Paragraph(escape(plain(display_text(value))).replace('\n', '<br/>'),
        label_style if row == 0 or column == 0 else body_style)
        for column, value in enumerate(values)] for row, values in enumerate(cells)]
    column_width = (W - 96 - 95) / 2
    table = Table(rows, colWidths=[95, column_width, column_width], repeatRows=1,
        hAlign='LEFT', spaceBefore=5, spaceAfter=16)
    table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 10), ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 10), ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('BACKGROUND', (0, 0), (-1, 0), HexColor('#EAF2F6')),
        ('BACKGROUND', (0, 2), (-1, 2), HexColor('#F7F9FA')),
        ('LINEBELOW', (0, 0), (-1, 0), .8, NAVY),
        ('LINEBELOW', (0, 1), (-1, -1), .5, LINE),
    ]))
    return table

def disclaimer_paragraphs(edition):
    source_name = plain(str(edition.get('sourceName') or 'the named source publication'))
    source_date = plain(str(edition.get('sourceDate') or 'the stated publication date'))
    attribution = (f'This edition is an authorized English translation of material published by {source_name} '
        f'on {source_date}, prepared and presented by GateX.')
    return [*DISCLAIMER_PARAGRAPHS[:3],
        ('Sources, rights and third-party material', attribution + ' ' + DISCLAIMER_PARAGRAPHS[3][1]),
        DISCLAIMER_PARAGRAPHS[4]]

def story(edition, scale=1.0):
    items = [Spacer(1, 1), PageBreak()]
    blocks = edition['blocks']
    styles = dict(STYLES)
    for name in ['lead', 'paragraph', 'observation', 'subheading', 'heading', 'bullet']:
        base = STYLES[name]
        styles[name] = ParagraphStyle(name, parent=base, fontSize=base.fontSize*scale,
            leading=base.leading*scale, spaceAfter=base.spaceAfter*scale, spaceBefore=base.spaceBefore*scale)
    tables = {index: cells for index in range(1, len(blocks))
        if (cells := comparison_table_cells(blocks, index)) is not None}
    index = 0
    while index < len(blocks):
        block = blocks[index]
        if index in tables:
            items.append(comparison_table(tables[index]))
            index += 3
            continue
        if block['type'] == 'divider':
            items.extend([Spacer(1, 6), Paragraph('* * *', STYLES['note'])])
        else:
            rendered = display_text(block['text'])
            if not rendered:
                index += 1
                continue
            text = escape(plain(rendered)).replace('\n', '<br/>')
            if block['type'] == 'bullet': text = '- ' + text
            kind = block['type']
            if kind == 'paragraph' and index == 0 and len(rendered) < 520:
                kind = 'lead'
            # Keep even a long numbered observation readable. Only a true section
            # title stays attached to the next paragraph, never a chain of headings.
            if kind in ('heading', 'subheading'):
                following = blocks[index+1]['type'] if index+1 < len(blocks) else None
                if len(rendered) > 155:
                    kind = 'paragraph'
                elif following in ('heading', 'subheading', 'divider', None):
                    kind = 'observation'
                elif len(rendered) > 105:
                    kind = 'subheading'
            text = re.sub(r'^(\d+[.)])(?=\s)', r'<font name="GXB" color="#00665D">\1</font>', text)
            items.append(Paragraph(text, styles[kind]))
        index += 1
    credit = photo_caption((edition.get('coverGeneration') or {}).get('source'))
    if credit:
        items.append(Paragraph(escape(plain(credit)), STYLES['note']))
    items.extend([PageBreak(), Paragraph('DISCLAIMER & IMPORTANT INFORMATION', STYLES['legal'])])
    for title, body in disclaimer_paragraphs(edition):
        items.append(Paragraph('<font name="GXB" color="#00665D">' + escape(title) + '.</font> ' +
            escape(plain(body)), STYLES['disclaimer']))
    return items

def validate_source(edition):
    assert ARCHIVE is not None, 'The preserved WeChat archive was not found'
    source = ARCHIVE / edition['archive']; lines = source.read_text().splitlines(); coverage = []
    for block in edition['blocks']:
        assert block['type'] in (*STYLES, 'divider')
        assert block['type'] == 'divider' or block['text'].strip()
        start, end = block['sourceLines']; assert 1 <= start <= end <= len(lines)
        coverage.extend(range(start, end + 1))
    assert len(coverage) == len(set(coverage)), 'Duplicated source-line coverage'
    assert set(coverage) == set(range(1, len(lines) + 1)), 'Incomplete source-line coverage'
    assert coverage == sorted(coverage), 'Source order changed'
    return source, lines

def build(edition):
    source, lines = validate_source(edition)
    OUT.mkdir(parents=True, exist_ok=True); TEMP.mkdir(parents=True, exist_ok=True)
    path = OUT / (edition['id'] + '.pdf'); draft = TEMP / path.name
    if path.exists():
        old_text = '\n'.join(p.extract_text() or '' for p in PdfReader(path).pages)
        if 'original English GateX research brief' in old_text or 'UNABRIDGED ENGLISH EDITION' in old_text:
            archived = OUT / ('superseded-briefs' if 'original English GateX research brief' in old_text else 'previous-full-text')
            archived.mkdir(exist_ok=True)
            for suffix in ('.pdf', '.json'):
                old = path.with_suffix(suffix)
                if old.exists(): shutil.copy2(old, archived / old.name)
    def compose(target, scale, total=None):
        doc = SimpleDocTemplate(str(target), pagesize=(W, H), rightMargin=48, leftMargin=48,
            topMargin=71, bottomMargin=62, title=edition['title'], author=edition['sourceName'],
            subject='Unabridged English translation - GateX Technology Frontiers')
        occupied = {}

        def record(item):
            if isinstance(item, (Paragraph, Table)):
                occupied[doc.page] = (H-77-doc.frame._y) / (H-145)

        doc.afterFlowable = record
        callback = lambda c, d: page_art(c, d, edition, total)
        doc.build(story(edition, scale), onFirstPage=callback, onLaterPages=callback)
        count = len(PdfReader(target).pages)
        return count, occupied.get(count-1, 0)

    # Avoid an almost empty last article page without squeezing a long article
    # into small print. The disclaimer always has an independent page.
    scale = 1.
    pages, fill = compose(draft, scale)
    if pages > 3 and fill < .43:
        for candidate in (.976, .949, .922, 1.034, 1.066):
            count, coverage = compose(draft, candidate)
            if count < pages or (count == pages and coverage > fill):
                scale, pages, fill = candidate, count, coverage
                if fill >= .48:
                    break
    actual, _ = compose(path, scale, pages)
    assert actual == pages
    page_text = [p.extract_text() or '' for p in PdfReader(path).pages]
    assert not any('\u4e00' <= char <= '\u9fff' for text in page_text for char in text)
    assert all(len(text.strip()) > 60 for text in page_text[1:]), 'Insufficient text on a non-cover page'
    # A complete cover can be very short. Compare the printed fields directly,
    # ignoring whitespace introduced by title wrapping and PDF extraction.
    cover = page_text[0]
    title = plain(edition['title']).strip()
    expected = f"GateX {edition['sourceDate']} TECHNOLOGY FRONTIERS {title}"
    assert title and ''.join(cover.split()) == ''.join(expected.split()), 'Cover text mismatch'
    assert edition['sourceName'] not in cover and 'translation' not in cover.lower()
    final_text = page_text[-1]
    assert 'DISCLAIMER & IMPORTANT INFORMATION' in final_text, 'Disclaimer must occupy one separate final page'
    assert all(title in final_text for title, _ in disclaimer_paragraphs(edition)), 'Disclaimer is incomplete'
    assert 'DISCLAIMER & IMPORTANT INFORMATION' not in page_text[-2]
    stamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
    record = {
        'id': edition['id'], 'section': 'technology-frontiers', 'kind': 'pdf',
        'title': edition['title'], 'summary': edition['listingDescription'],
        'publisher': 'GateX Intelligence', 'sourceName': edition['sourceName'], 'sourceUrl': edition.get('sourceUrl', ''),
        'publishedAt': edition['publishedAt'], 'language': 'English', 'pageCount': pages,
        'coverImageUrl': '/images/technology-frontiers/' + edition['id'] + '-illustrated.jpg',
        'coverStyle': 'full-page',
        'status': 'published', 'order': edition.get('order', 0),
        'fileName': path.name, 'objectKey': 'intelligence-content/files/' + edition['id'] + '/' + REVISION + '.pdf',
        'coverImageSource': (edition.get('coverGeneration') or {}).get('source'),
        'byteSize': path.stat().st_size, 'createdAt': edition.get('createdAt', stamp), 'updatedAt': stamp,
    }
    path.with_suffix('.json').write_text(json.dumps(record, indent=2) + '\n')
    return {'id': edition['id'], 'pdf': str(path), 'pages': pages, 'bytes': path.stat().st_size,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
        'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'source_lines': len(lines), 'covered_source_lines': len(lines),
        'translation_blocks': len(edition['blocks']), 'translated_words': len(' '.join(b['text'] for b in edition['blocks']).split())}

if __name__ == '__main__':
    editions = [json.loads(path.read_text()) for path in sorted(CONTENT.glob('*.json'))]
    assert editions, 'No translated editions are available'
    art_manifest = json.loads((CONTENT / 'covers/manifest.json').read_text())
    art_by_id = {art['id']: art for art in art_manifest}
    for edition in editions:
        art = art_by_id[edition['id']]
        assert art['provider'] == 'APIMart' and art['taskId'], 'Cover must be independently generated'
        assert hashlib.sha256((CONTENT / 'covers' / (edition['id'] + '.jpg')).read_bytes()).hexdigest() == art['sha256']
    assert len({art_by_id[e['id']]['sha256'] for e in editions}) == len(editions), 'Do not reuse article artwork'
    assert len({art_by_id[e['id']]['taskId'] for e in editions}) == len(editions), 'Each article needs its own image task'
    results = [build(edition) for edition in editions]
    (OUT / 'manifest.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))
