"""Traceable snapshots, never measurement or article verification."""
import csv
import io
import json
from datetime import datetime, timezone

DISCLAIMER = 'Human-reviewed snapshot only; not independently verified article or measurement order. The specialist remains responsible for quantities, units, linkage and procurement.'


def now():
    return datetime.now(timezone.utc).isoformat()


def snapshot(review, mode):
    return dict(review, mode=mode, generated_at=now(), disclaimer=DISCLAIMER,
                unresolved_ids=[i['id'] for i in review['items'] if i['status'] != 'reviewed'])


def safe(value):
    text = str(value or '')
    return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) or text.startswith(('\t', '\r', '\n')) else text


def render(review, mode, fmt):
    data = snapshot(review, mode)
    if fmt == 'json':
        return json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
    output = io.StringIO(newline='')
    fields = ['item_id', 'designation', 'title', 'unit', 'quantity', 'status', 'rationale',
              'selected_evidence_ids', 'source_evidence_json', 'fingerprint', 'mode', 'limitations', 'disclaimer']
    writer = csv.writer(output)
    writer.writerow(fields)
    for item in review['items']:
        d = item['decision'] if item['status'] == 'reviewed' else None
        row = [item['id'], item['designation'], item['title'], d['unit'] if d else '',
               d['quantity'] if d else '', item['status'], d['rationale'] if d else '',
               json.dumps(d['evidence_ids'] if d else []), json.dumps(item['evidence'], ensure_ascii=False),
               item['fingerprint'], mode, json.dumps(review['limitations'], ensure_ascii=False), DISCLAIMER]
        writer.writerow([value if index == 4 else safe(value) for index, value in enumerate(row)])
    return output.getvalue().encode('utf-8')
