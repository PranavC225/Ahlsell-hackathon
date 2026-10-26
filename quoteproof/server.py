"""Bounded local HTTP surface; no directory serving or runtime model calls."""
import json
import re
import sqlite3
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from . import engine, exports
from .store import Store, StoreError


class HTTPError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Application:
    def __init__(self, repo_root, db):
        self.root = Path(repo_root)
        self.store = Store(db)
        self.lock = threading.RLock()

    def review(self):
        return self.store.review(engine.build_review(self.root))


def create_server(repo_root, db, port=0, host='127.0.0.1'):
    app = Application(repo_root, db)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send(self, status, body, mime='application/json; charset=utf-8', disposition=None):
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            if disposition:
                self.send_header('Content-Disposition', disposition)
            self.end_headers()
            self.wfile.write(body)

        def json(self, status, data):
            self.send(status, json.dumps(data, ensure_ascii=False).encode())

        def dispatch(self):
            try:
                with app.lock:
                    self.route()
            except HTTPError as exc:
                self.close_connection = True
                self.json(exc.status, {'error': exc.message})
            except (engine.EvidenceError, StoreError) as exc:
                self.json(500, {'error': str(exc)})
            except sqlite3.Error:
                self.json(500, {'error': 'Unable to open or operate review database'})
            except OSError:
                self.json(500, {'error': 'Unable to open or read application inputs'})

        def route(self):
            url = urlsplit(self.path)
            path = unquote(url.path)
            query = parse_qs(url.query, keep_blank_values=True)
            if self.command not in ('GET', 'PUT'):
                raise HTTPError(405, 'Unsupported HTTP method')
            if self.command == 'PUT':
                if not path.startswith('/api/decisions/') or query:
                    raise HTTPError(405, 'PUT is supported only for decisions')
                origin = self.headers.get('Origin')
                if origin is not None and origin not in ('http://' + self.headers.get('Host', ''), 'https://' + self.headers.get('Host', '')):
                    raise HTTPError(403, 'Cross-origin mutation rejected')
                if self.headers.get('Content-Type', '').split(';')[0].strip().lower() != 'application/json':
                    raise HTTPError(415, 'application/json required')
                length = self.headers.get('Content-Length', '')
                if self.headers.get('Transfer-Encoding') or not length.isdecimal():
                    raise HTTPError(400, 'Valid Content-Length required')
                if int(length) > 65536:
                    raise HTTPError(413, 'Request body exceeds 64KiB')
                try:
                    def pairs(values):
                        result = {}
                        for key, value in values:
                            if key in result:
                                raise ValueError('Duplicate JSON key')
                            result[key] = value
                        return result
                    payload = json.loads(self.rfile.read(int(length)), object_pairs_hook=pairs,
                                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
                except (ValueError, UnicodeError):
                    raise HTTPError(400, 'Malformed JSON')
                review = app.review()
                item = next((i for i in review['items'] if i['id'] == path[len('/api/decisions/'):]), None)
                if item is None:
                    raise HTTPError(404, 'Unknown item ID')
                keys = {'quantity', 'unit', 'rationale', 'evidence_ids', 'fingerprint'}
                if type(payload) is not dict or set(payload) != keys:
                    raise HTTPError(400, 'Expected exactly the decision object fields')
                q, unit, rationale, ids, fingerprint = (payload[k] for k in ('quantity', 'unit', 'rationale', 'evidence_ids', 'fingerprint'))
                if type(q) is not str or not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', q):
                    raise HTTPError(400, 'Quantity must be an ordinary nonnegative decimal string')
                if type(unit) is not str or unit not in engine.SUPPORTED_UNITS:
                    raise HTTPError(400, 'Unsupported unit')
                if type(rationale) is not str or not rationale.strip() or len(rationale) > 4000:
                    raise HTTPError(400, 'Rationale must be nonblank and at most 4000 characters')
                valid_ids = {e['id'] for e in item['evidence']}
                if type(ids) is not list or not ids or any(type(i) is not str or i not in valid_ids for i in ids) or len(set(ids)) != len(ids):
                    raise HTTPError(400, 'Select unique evidence IDs belonging to this item')
                if type(fingerprint) is not str or not re.fullmatch('[0-9a-f]{64}', fingerprint):
                    raise HTTPError(400, 'Invalid fingerprint')
                if fingerprint != item['fingerprint']:
                    raise HTTPError(409, 'Evidence fingerprint changed; reload and re-review')
                decision = dict(payload, item_id=item['id'], updated_at=exports.now())
                app.store.save(decision)
                _, audit = app.store.read()
                self.json(200, dict(decision=decision, status='reviewed', audit=[a for a in audit if a['item_id'] == item['id']]))
                return
            if path not in ('/api/source', '/api/export') and query:
                raise HTTPError(400, 'Unexpected query options')
            static = {'/': ('index.html', 'text/html'), '/index.html': ('index.html', 'text/html'),
                      '/styles.css': ('styles.css', 'text/css'), '/app.mjs': ('app.mjs', 'text/javascript')}
            if path in static:
                name, mime = static[path]
                self.send(200, (Path(__file__).parent / 'static' / name).read_bytes(), mime + '; charset=utf-8')
            elif path == '/health':
                self.json(200, {'status': 'ok'})
            elif path == '/api/review':
                self.json(200, app.review())
            elif path == '/api/audit':
                self.json(200, {'audit': app.store.read()[1]})
            elif path == '/api/source':
                if set(query) != {'path'} or len(query['path']) != 1:
                    raise HTTPError(400, 'Exactly one source path required')
                source = query['path'][0]
                try:
                    file = engine.source_path(app.root, source)
                except engine.EvidenceError as exc:
                    raise HTTPError(404 if str(exc).startswith('Missing required source:') else 400, str(exc))
                mime = {'.pdf': 'application/pdf', '.csv': 'text/csv; charset=utf-8', '.md': 'text/plain; charset=utf-8'}[file.suffix]
                self.send(200, file.read_bytes(), mime, 'inline' if file.suffix == '.pdf' else None)
            elif path == '/api/export':
                if set(query) != {'format', 'mode'} or any(len(v) != 1 for v in query.values()):
                    raise HTTPError(400, 'Exactly one format and mode required')
                fmt, mode = query['format'][0], query['mode'][0]
                if fmt not in ('json', 'csv') or mode not in ('draft', 'final'):
                    raise HTTPError(400, 'Unsupported export options')
                review = app.review()
                if mode == 'final' and (not review['items'] or any(i['status'] != 'reviewed' for i in review['items'])):
                    raise HTTPError(409, 'Every in-scope item needs a current human decision')
                self.send(200, exports.render(review, mode, fmt),
                          ('application/json' if fmt == 'json' else 'text/csv') + '; charset=utf-8',
                          f'attachment; filename="quoteproof-{mode}.{fmt}"')
            else:
                raise HTTPError(404, 'Unknown route')

        do_GET = do_PUT = do_POST = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = do_TRACE = do_CONNECT = dispatch

        def send_error(self, code, message=None, explain=None):
            self.json(code, {'error': message or 'HTTP request rejected'})

    server = ThreadingHTTPServer((host, port), Handler)
    server.app = app
    return server
