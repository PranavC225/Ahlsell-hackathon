import argparse
from pathlib import Path
import sqlite3
import sys
from .server import create_server


def main():
    parser = argparse.ArgumentParser(description='Local single-user QuoteProof review desk')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--db', type=Path, default=Path(__file__).parent / '.local/reviews.sqlite3')
    parser.add_argument('--repo-root', type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error('port must be 0..65535')
    try:
        server = create_server(args.repo_root, args.db, args.port)
    except (OSError, sqlite3.Error):
        print('QuoteProof: unable to open listener or review database', file=sys.stderr)
        return 1
    print(f'QuoteProof listening on http://127.0.0.1:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        print('QuoteProof stopped', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
