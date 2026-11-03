"""Connection-per-operation SQLite decision ledger."""
import json
import re
import sqlite3
from contextlib import contextmanager
from . import engine
from pathlib import Path


class StoreError(Exception):
    """Malformed persisted decision data."""


def decode_snapshot(value, item_id):
    try:
        data = json.loads(value)
    except json.JSONDecodeError as exc:
        raise StoreError('Malformed stored decision JSON') from exc
    fields = {'item_id', 'quantity', 'unit', 'rationale', 'evidence_ids', 'fingerprint', 'updated_at'}
    if (type(data) is not dict or set(data) != fields
            or data['item_id'] != item_id
            or type(data['quantity']) is not str or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', data['quantity'])
            or type(data['unit']) is not str or data['unit'] not in engine.SUPPORTED_UNITS
            or type(data['rationale']) is not str or not data['rationale'].strip() or len(data['rationale']) > 4000
            or type(data['fingerprint']) is not str or not re.fullmatch('[0-9a-f]{64}', data['fingerprint'])
            or type(data['updated_at']) is not str or not data['updated_at'].strip()
            or type(data['evidence_ids']) is not list or not data['evidence_ids']
            or any(type(i) is not str or not i for i in data['evidence_ids'])
            or len(set(data['evidence_ids'])) != len(data['evidence_ids'])):
        raise StoreError('Invalid stored decision schema')
    return data


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS decisions (item_id TEXT PRIMARY KEY, snapshot TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL, snapshot TEXT NOT NULL);
                CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
                    BEGIN SELECT RAISE(ABORT, 'immutable audit'); END;
                CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
                    BEGIN SELECT RAISE(ABORT, 'immutable audit'); END;
            ''')

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def read(self):
        with self.transaction() as db:
            db.execute('BEGIN')
            decisions = {key: decode_snapshot(value, key) for key, value in db.execute('SELECT item_id,snapshot FROM decisions')}
            audit = []
            for key, item, value in db.execute('SELECT id,item_id,snapshot FROM audit ORDER BY id'):
                decision = decode_snapshot(value, item)
                audit.append(dict(id=key, item_id=item, action='decision_saved', decision=decision,
                                  created_at=decision['updated_at']))
        return decisions, audit

    def save(self, decision):
        snapshot = json.dumps(decision, ensure_ascii=False)
        with self.transaction() as db:
            db.execute('INSERT INTO decisions VALUES (?,?) ON CONFLICT(item_id) DO UPDATE SET snapshot=excluded.snapshot',
                       (decision['item_id'], snapshot))
            db.execute('INSERT INTO audit(item_id,snapshot) VALUES (?,?)', (decision['item_id'], snapshot))

    def review(self, review):
        decisions, audit = self.read()
        for item in review['items']:
            decision = decisions.get(item['id'])
            if decision and decision['fingerprint'] == item['fingerprint']:
                if not set(decision['evidence_ids']) <= {e['id'] for e in item['evidence']}:
                    raise StoreError('Stored decision references invalid evidence')
            item.update(decision=decision, status=('pending' if decision is None else
                        'reviewed' if decision['fingerprint'] == item['fingerprint'] else 'stale'),
                        audit=[entry for entry in audit if entry['item_id'] == item['id']])
        review['audit'] = audit
        return review
