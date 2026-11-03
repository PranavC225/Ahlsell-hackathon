import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from quoteproof.store import Store, StoreError


class StoreTests(unittest.TestCase):
    def test_connections_close_including_failures(self):
        connections = []
        class Tracking(sqlite3.Connection):
            closed = False
            def close(self):
                super().close()
                self.closed = True
        def connect(store):
            db = sqlite3.connect(store.path, factory=Tracking)
            connections.append(db)
            return db
        with tempfile.TemporaryDirectory() as tmp, patch.object(Store, 'connect', connect):
            store = Store(Path(tmp) / 'test.db')
            self.assertTrue(connections[-1].closed)
            store.read()
            self.assertTrue(connections[-1].closed)
            decision = dict(item_id='one', quantity='1', unit='ST', rationale='test',
                            evidence_ids=['ev'], fingerprint='a'*64, updated_at='today')
            store.save(decision)
            self.assertTrue(connections[-1].closed)
            with store.transaction() as db:
                db.execute("CREATE TRIGGER fail BEFORE INSERT ON audit BEGIN SELECT RAISE(ABORT, 'test'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                store.save(dict(decision, quantity='2'))
            self.assertTrue(connections[-1].closed)
            with store.transaction() as db:
                db.execute("UPDATE decisions SET snapshot='{' ")
            with self.assertRaises(StoreError):
                store.read()
            self.assertTrue(connections[-1].closed)
            with store.transaction() as db:
                db.execute('DROP TABLE decisions')
            with self.assertRaises(sqlite3.Error):
                store.read()
            self.assertTrue(all(db.closed for db in connections))
        with tempfile.TemporaryDirectory() as tmp, patch.object(Store, 'connect', connect):
            path = Path(tmp) / 'bad.db'
            db = sqlite3.connect(path)
            db.execute('CREATE VIEW audit AS SELECT 1')
            db.close()
            with self.assertRaises(sqlite3.Error):
                Store(path)
            self.assertTrue(connections[-1].closed)
