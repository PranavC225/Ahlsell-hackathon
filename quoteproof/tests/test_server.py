import csv
import io
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from unittest.mock import patch
from quoteproof import engine
from quoteproof.server import create_server

ROOT = Path(__file__).resolve().parents[2]


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / engine.PROJECT, self.root / engine.PROJECT)
        self.db = self.root / 'reviews.sqlite3'
        self.start()

    def start(self):
        self.server = create_server(self.root, self.db)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def tearDown(self):
        self.stop()
        self.temp.cleanup()

    def request(self, path, data=None, method='GET', headers=None):
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers or {})
        try:
            response = urllib.request.urlopen(req)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            return response.status, response.headers, response.read()

    def get(self, path):
        status, _, body = self.request(path)
        return status, json.loads(body)

    def save(self, item, **changes):
        payload = dict(quantity='5', unit='ST', rationale='Explicit human assumption',
                       evidence_ids=[item['evidence'][0]['id']], fingerprint=item['fingerprint'])
        payload.update(changes)
        return self.request('/api/decisions/' + urllib.parse.quote(item['id'], safe=''),
                            json.dumps(payload).encode(), 'PUT', {'Content-Type': 'application/json'})

    def test_real_workflow_restart_stale(self):
        review = self.get('/api/review')[1]
        h1 = next(i for i in review['items'] if i['designation'] == 'H1')
        self.assertEqual([e['quantity'] for e in h1['evidence'] if e['kind'] == 'customer_count'], ['5'])
        self.assertEqual(sum(e['kind'] == 'requested_room' for e in h1['evidence']), 4)
        self.assertEqual(sum(e['kind'] == 'drawing_text' for e in h1['evidence']), 10)
        self.assertEqual(self.get('/api/export?format=json&mode=final')[0], 409)
        draft = self.get('/api/export?format=json&mode=draft')[1]
        self.assertEqual(len(draft['unresolved_ids']), len(review['items']))
        self.assertEqual(self.save(h1)[0], 200)
        self.assertEqual(self.save(h1, rationale='=HYPERLINK("evil")')[0], 200)
        self.assertEqual(len(self.get('/api/audit')[1]['audit']), 2)
        self.assertEqual(self.get('/api/export?format=json&mode=final')[0], 409)
        rows = list(csv.DictReader(io.StringIO(self.request('/api/export?format=csv&mode=draft')[2].decode())))
        row = next(r for r in rows if r['item_id'] == h1['id'])
        self.assertTrue(row['rationale'].startswith("'="))
        self.assertEqual(row['quantity'], '5')
        self.assertEqual(len(rows), len(review['items']))
        self.stop()
        self.start()
        self.assertEqual(next(i for i in self.get('/api/review')[1]['items'] if i['id'] == h1['id'])['status'], 'reviewed')
        source = self.root / engine.CUSTOMER
        source.write_text(source.read_text().replace(',5\n', ',6\n', 1))
        current = next(i for i in self.get('/api/review')[1]['items'] if i['id'] == h1['id'])
        self.assertEqual(current['status'], 'stale')
        draft = self.get('/api/export?format=json&mode=draft')[1]
        stale = next(i for i in draft['items'] if i['id'] == h1['id'])
        self.assertEqual(stale['decision']['quantity'], '5')
        self.assertEqual(len(stale['audit']), 2)
        rows = list(csv.DictReader(io.StringIO(self.request('/api/export?format=csv&mode=draft')[2].decode())))
        row = next(r for r in rows if r['item_id'] == h1['id'])
        for field in ('quantity', 'unit'):
            self.assertEqual(row[field], '')
        self.assertEqual(json.loads(row['selected_evidence_ids']), [])
        self.assertEqual(self.request('/api/export?format=csv&mode=final')[0], 409)
        self.assertEqual(self.save(h1)[0], 409)
        self.assertEqual(len(self.get('/api/audit')[1]['audit']), 2)
        self.assertEqual(self.get('/api/export?format=json&mode=final')[0], 409)

    def test_invalid_and_assets(self):
        for path, mime in [('/', 'text/html'), ('/app.mjs', 'text/javascript'), ('/styles.css', 'text/css')]:
            status, headers, body = self.request(path)
            self.assertEqual(status, 200)
            self.assertIn(mime, headers['Content-Type'])
            self.assertTrue(body)
        self.assertEqual(self.get('/health')[0], 200)
        pdf = '/api/source?path=' + urllib.parse.quote(engine.DRAWINGS[0])
        self.assertTrue(self.request(pdf)[2].startswith(b'%PDF'))
        self.assertEqual(self.request('/api/source?path=' + engine.CUSTOMER)[2], (self.root / engine.CUSTOMER).read_bytes())
        for path in ['/engine.py', '/api/source?path=../README.md', '/api/export?format=xml&mode=draft', '/api/review?x=1']:
            self.assertIn('error', self.get(path)[1])
        items = self.get('/api/review')[1]['items']
        h1 = items[0]
        self.assertEqual(self.save(dict(h1, id='unknown-item'))[0], 404)
        other = next(e['id'] for i in items[1:] for e in i['evidence'])
        self.assertEqual(self.save(h1, evidence_ids=[other])[0], 400)
        for changes in [dict(quantity=5), dict(quantity=True), dict(quantity='NaN'), dict(quantity='1e3'), dict(quantity='-1'), dict(quantity='Infinity'),
                        dict(unit=[]), dict(rationale=' '), dict(rationale='x'*4001),
                        dict(evidence_ids=['unknown']), dict(evidence_ids=[h1['evidence'][0]['id']]*2),
                        dict(fingerprint=None)]:
            self.assertEqual(self.save(h1, **changes)[0], 400)
        for body in [b'[]', b'{}', b'null', b'{', b'{"quantity":NaN}', b'{"quantity":"1","quantity":"2"}',
                     json.dumps(dict(quantity='5', unit='ST', rationale='ok', evidence_ids=[h1['evidence'][0]['id']])).encode()]:
            self.assertEqual(self.request('/api/decisions/' + h1['id'], body, 'PUT', {'Content-Type':'application/json'})[0], 400)
        self.assertEqual(self.request('/api/decisions/' + h1['id'], b'{}', 'PUT')[0], 415)
        self.assertEqual(self.request('/api/decisions/' + h1['id'], b'{}', 'PUT', {'Content-Type':'application/json','Origin':'https://evil.example'})[0], 403)
        self.assertEqual(self.request('/api/review', method='POST')[0], 405)
        self.assertEqual(self.request('/api/decisions/x', b'x'*65537, 'PUT', {'Content-Type':'application/json'})[0], 413)
        self.assertEqual(self.get('/api/audit')[1]['audit'], [])
        (self.root / engine.ROOM_SPEC).unlink()
        self.assertEqual(self.request('/api/source?path=' + engine.ROOM_SPEC)[0], 404)
        self.assertEqual(self.get('/api/review')[0], 500)

    def test_atomicity_and_immutable_audit(self):
        item = self.get('/api/review')[1]['items'][0]
        self.assertEqual(self.save(item)[0], 200)
        before = self.server.app.store.read()
        with self.server.app.store.transaction() as db:
            db.execute("CREATE TRIGGER fail_audit BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT, 'test failure'); END")
        self.assertEqual(self.save(item, quantity='9')[0], 500)
        self.assertEqual(self.server.app.store.read(), before)
        for sql in ('UPDATE audit SET snapshot= snapshot', 'DELETE FROM audit'):
            with self.assertRaises(sqlite3.IntegrityError):
                with self.server.app.store.transaction() as db:
                    db.execute(sql)
        self.assertEqual(self.server.app.store.read(), before)

    def test_corrupted_snapshots(self):
        item = self.get('/api/review')[1]['items'][0]
        self.assertEqual(self.save(item)[0], 200)
        original = self.server.app.store.read()[0][item['id']]
        for value in ('{', '[]', json.dumps(dict(original, quantity='-1')),
                      json.dumps(dict(original, evidence_ids=['cross-item']))):
            with self.server.app.store.transaction() as db:
                db.execute('UPDATE decisions SET snapshot=?', (value,))
            for route in ('/api/review', '/api/export?format=json&mode=draft'):
                status, result = self.get(route)
                self.assertEqual(status, 500)
                self.assertIn('stored', result['error'].lower())
        with self.server.app.store.transaction() as db:
            db.execute('UPDATE decisions SET snapshot=?', (json.dumps(original),))
            db.execute('DROP TRIGGER audit_no_update')
            db.execute('UPDATE audit SET snapshot=?', ('{}',))
        for route in ('/api/audit', '/api/review'):
            self.assertEqual(self.get(route)[0], 500)

    def test_all_reviewed_synthetic_gate(self):
        fixture = dict(schema_version='1.0', project='synthetic', supported_units=['ST'], sources=[],
                       limitations=['Not measured'], summary={}, items=[dict(id='opaque', designation=None,
                       title='Unlinked', evidence=[dict(id='ev-one', source='fixture', quantity='2', unit='M2')],
                       fingerprint='a'*64, issues=[])])
        with patch('quoteproof.engine.build_review', side_effect=lambda _: json.loads(json.dumps(fixture))):
            self.assertEqual(self.get('/api/export?format=json&mode=final')[0], 409)
            self.assertEqual(self.save(fixture['items'][0])[0], 200)
            status, result = self.get('/api/export?format=json&mode=final')
            self.assertEqual(status, 200)
            self.assertEqual(result['unresolved_ids'], [])
            self.assertEqual(result['items'][0]['decision']['quantity'], '5')
            status, _, body = self.request('/api/export?format=csv&mode=final')
            self.assertEqual(status, 200)
            rows = list(csv.DictReader(io.StringIO(body.decode())))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['quantity'], '5')
            self.assertEqual(rows[0]['unit'], 'ST')
            self.assertNotIn('total', rows[0])
            fixture['items'][0]['fingerprint'] = 'b'*64
            self.assertEqual(self.get('/api/export?format=json&mode=final')[0], 409)


if __name__ == '__main__':
    unittest.main()
