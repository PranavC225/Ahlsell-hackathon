"""Deterministic Project 4 evidence ledger; no inferred take-off or article mapping."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

PROJECT = 'project-4-health-centre'
SUPPORTED_UNITS = ('ST', 'FRP', 'M', 'M2')
DRAWINGS = tuple(f'{PROJECT}/drawings/{name}.pdf' for name in (
    'A-40-1-1091', 'A-40-1-1092', 'A-40-1-1101', 'A-40-1-1102',
    'A-40-1-1103', 'A-40-1-1111', 'A-40-1-1122', 'A-46-4-02',
    'A-46-4-04', 'A-46-4-06', 'A-46-4-11'))
CUSTOMER = f'{PROJECT}/customer-count.csv'
QUOTE = f'{PROJECT}/reference-quote.csv'
EMAIL = f'{PROJECT}/customer-request.md'
ROOM_SPEC = f'{PROJECT}/rumsbeskrivning.pdf'
ALLOWED_SOURCES = (CUSTOMER, QUOTE, EMAIL, ROOM_SPEC) + DRAWINGS
CODE = re.compile(r'^(?:H|KL)[0-9]{1,2}$')


class EvidenceError(ValueError):
    """Required input or extraction is unavailable or malformed."""


def source_path(repo_root, source):
    """Resolve only fixed Project 4 assets, rejecting symlink escapes."""
    if source not in ALLOWED_SOURCES:
        raise EvidenceError('Source is not allowlisted')
    root = Path(repo_root).resolve()
    path = (root / source).resolve()
    if not path.is_relative_to(root):
        raise EvidenceError(f'Source escapes repository: {source}')
    if not path.is_file():
        raise EvidenceError(f'Missing required source: {source}')
    return path


def quantity(text, context):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', text):
        raise EvidenceError(f'Invalid nonnegative decimal quantity at {context}: {text!r}')
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise EvidenceError(f'Invalid quantity at {context}') from exc
    if not value.is_finite():
        raise EvidenceError(f'Nonfinite quantity at {context}')
    return format(value, 'f')


def csv_rows(text, columns, source):
    try:
        reader = csv.DictReader(io.StringIO(text), strict=True)
        if reader.fieldnames != columns:
            raise EvidenceError(f'Unexpected CSV columns: {source}')
        rows = []
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise EvidenceError(f'Malformed CSV row at {source}:{reader.line_num}')
            rows.append((reader.line_num, row))
        if not rows:
            raise EvidenceError(f'Empty CSV: {source}')
        return rows
    except csv.Error as exc:
        raise EvidenceError(f'Malformed CSV: {source}: {exc}') from exc


def drawing_words(path, source):
    try:
        result = subprocess.run(['pdftotext', '-bbox', str(path), '-'],
                                capture_output=True, check=False, timeout=60)
    except FileNotFoundError as exc:
        raise EvidenceError('Missing prerequisite: pdftotext (Poppler)') from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EvidenceError(f'PDF extraction failed: {source}') from exc
    if result.returncode:
        raise EvidenceError(f'pdftotext failed for {source} (exit {result.returncode})')
    try:
        tree = ET.fromstring(result.stdout)
        pages = list(tree.iter('{http://www.w3.org/1999/xhtml}page'))
        if not pages:
            raise EvidenceError(f'No pages in bbox XML: {source}')
        words = []
        for page_number, page in enumerate(pages, 1):
            for index, word in enumerate(page.iter('{http://www.w3.org/1999/xhtml}word'), 1):
                code = word.text or ''
                if not CODE.fullmatch(code):
                    continue
                bbox = [quantity(word.attrib[key], f'{source} bbox {key}')
                        for key in ('xMin', 'yMin', 'xMax', 'yMax')]
                if Decimal(bbox[0]) > Decimal(bbox[2]) or Decimal(bbox[1]) > Decimal(bbox[3]):
                    raise EvidenceError(f'Inverted bbox: {source}')
                words.append((code, {'page': page_number, 'word': index, 'bbox': bbox}))
        return words
    except (ET.ParseError, KeyError) as exc:
        raise EvidenceError(f'Malformed bbox XML: {source}') from exc


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def build_review(repo_root: Path) -> dict:
    paths = {source: source_path(repo_root, source) for source in ALLOWED_SOURCES}
    try:
        raw = {source: path.read_bytes() for source, path in paths.items()}
        text = {source: raw[source].decode('utf-8-sig') for source in (CUSTOMER, QUOTE, EMAIL)}
    except (OSError, UnicodeError) as exc:
        raise EvidenceError('Unable to read required Project 4 input') from exc
    hashes = {source: hashlib.sha256(data).hexdigest() for source, data in raw.items()}
    items = {}
    limitations = [
        'Drawing text occurrences are mentions, not physical item quantities; notes and elevations can repeat codes.',
        'No inferred room allocations, geometry measurements, article equivalence or pack conversions.',
        'Linked Typrum room-type standard is missing; opaque customer types require manual review.',
        'Room description is available as a source but is not extracted in phase 1.',
        'Matching customer and quote quantities are not verified quantities; evidence kinds remain separate.',
    ]

    def add(key, designation, title, kind, source, locator, qty, unit, description, **fields):
        item = items.setdefault(key, dict(id=key, designation=designation, title=title,
                                         evidence=[], issues=[]))
        identity = {'item': key, 'kind': kind, 'source': source, 'locator': locator}
        item['evidence'].append(dict(id='ev-' + digest(identity), kind=kind, source=source,
                                    locator=locator, quantity=qty, unit=unit,
                                    description=description, **fields))

    customer_rows = csv_rows(text[CUSTOMER], ['group', 'item', 'count'], CUSTOMER)
    for rownum, row in customer_rows:
        label = row['item']
        if not label.strip() or not row['group'].strip():
            raise EvidenceError(f'Empty customer label at row {rownum}')
        match = re.match(r'^((?:H|KL)[0-9]{1,2})(?:,|$)', label)
        code = match[1] if match else None
        key = 'designation:' + code if code else 'customer:' + digest([row['group'], label])
        add(key, code, label, 'customer_count', CUSTOMER, {'row': rownum},
            quantity(row['count'], f'{CUSTOMER}:{rownum}'), 'ST', label,
            code=code, group=row['group'])

    current = None
    room_count = 0
    for line_number, line in enumerate(text[EMAIL].splitlines(), 1):
        if not line.startswith('> |'):
            continue
        cells = [cell.strip() for cell in line[2:].split('|')[1:-1]]
        if len(cells) != 3:
            raise EvidenceError(f'Malformed email table at line {line_number}')
        code, rooms, drawing = cells
        if code == 'Hylla' or code.startswith('---'):
            continue
        if code:
            if not CODE.fullmatch(code):
                raise EvidenceError(f'Invalid email designation at line {line_number}')
            current = code
        if not current or f'{PROJECT}/drawings/{drawing}.pdf' not in DRAWINGS:
            raise EvidenceError(f'Invalid email assignment at line {line_number}')
        for room in rooms.split(','):
            room = room.strip()
            if not re.fullmatch(r'A[0-9]-[0-9]{3}', room):
                raise EvidenceError(f'Invalid email room at line {line_number}')
            add('designation:' + current, current, current, 'requested_room', EMAIL,
                {'line': line_number, 'room': room}, '1', 'ST',
                f'{current} requested for {room}', code=current, room=room, drawing_ref=drawing)
            room_count += 1
    if not room_count:
        raise EvidenceError('Missing email room-assignment table')

    quote_rows = csv_rows(text[QUOTE], ['position', 'drawing_ref', 'article_no', 'description',
                                      'unit', 'quantity', 'line_type', 'specialist_note'], QUOTE)
    excluded = 0
    for rownum, row in quote_rows:
        qty = quantity(row['quantity'], f'{QUOTE}:{rownum}')
        if row['unit'] not in SUPPORTED_UNITS:
            raise EvidenceError(f'Unsupported quote unit at row {rownum}: {row["unit"]}')
        if not row['description'].strip() or not row['line_type'].strip():
            raise EvidenceError(f'Empty quote description/type at row {rownum}')
        demand = row['line_type'] in ('item', 'item (non-stock)')
        excluded += not demand
        code = row['drawing_ref'].strip() or None
        key = 'designation:' + code if code else 'quote:' + (row['position'] or str(rownum))
        add(key, code, row['description'], 'quote_line', QUOTE, {'row': rownum}, qty,
            row['unit'], row['description'], code=code, article=row['article_no'] or None,
            position=row['position'], notes=row['specialist_note'], line_type=row['line_type'],
            claimed_demand=demand)
    if excluded:
        limitations.append(f'{excluded} quote equivalents/alternatives/suggestions/services are visible but excluded from claimed demand.')

    for source in DRAWINGS:
        for code, locator in drawing_words(paths[source], source):
            add('designation:' + code, code, code, 'drawing_text', source, locator,
                None, None, f'Exact text mention {code}; not an item count', code=code)

    def issue(item, code, message):
        item['issues'].append(dict(code=code, severity='warning', message=message))

    for item in items.values():
        evidence = sorted(item['evidence'], key=lambda e: (e['kind'], e['source'], json.dumps(e['locator'], sort_keys=True)))
        item['evidence'] = evidence
        kinds = {e['kind'] for e in evidence}
        customers = [e for e in evidence if e['kind'] == 'customer_count']
        rooms = [e for e in evidence if e['kind'] == 'requested_room']
        if customers and rooms:
            if len(customers) != 1:
                issue(item, 'ambiguous_customer_count', 'Multiple customer claims; no automatic aggregation.')
            elif Decimal(customers[0]['quantity']) != Decimal(len(rooms)):
                issue(item, 'customer_room_mismatch', 'Customer quantity differs from number of requested room assignments.')
        if 'drawing_text' in kinds:
            issue(item, 'text_mention_review', 'Text mentions require review; they are not measured placements.')
        if item['designation'] is None:
            issue(item, 'missing_link', 'Opaque source entry has no explicit designation link; manual review required.')
        for missing in ('customer_count', 'quote_line'):
            if missing not in kinds:
                issue(item, 'missing_' + missing, f'No linked {missing} evidence; do not infer a mapping.')
        units = {e['unit'] for e in evidence if e['unit'] is not None}
        if len(units) > 1:
            issue(item, 'unit_difference', 'Linked evidence uses different units; no conversion or mixed-unit arithmetic.')
        item['fingerprint'] = digest({'evidence': evidence,
            'source_sha256': {s: hashes[s] for s in sorted({e['source'] for e in evidence})}})
    ordered = sorted(items.values(), key=lambda item: item['id'])
    return dict(schema_version='1.0', project=PROJECT, supported_units=list(SUPPORTED_UNITS),
                items=ordered, limitations=limitations, sources=list(ALLOWED_SOURCES),
                summary=dict(items=len(ordered), evidence=sum(len(i['evidence']) for i in ordered),
                             customer_rows=len(customer_rows), quote_rows=len(quote_rows),
                             requested_room_assignments=room_count,
                             drawing_text_mentions=sum(e['kind'] == 'drawing_text' for i in ordered for e in i['evidence']),
                             items_with_issues=sum(bool(i['issues']) for i in ordered)))


def main():
    try:
        review = build_review(Path(__file__).resolve().parent.parent)
        print(json.dumps(review, ensure_ascii=False, indent=2))
    except EvidenceError as exc:
        print(f'QuoteProof: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
