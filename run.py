"""Start AssetLogic and open it in the default web browser.

Usage:
    python run.py                 # http://127.0.0.1:5000
    python run.py --port 8080     # different port
    python run.py --no-browser    # don't open a browser tab
    python run.py --db path.db    # use a different database file
"""

import argparse
import threading
import webbrowser

from assetlogic.web import create_app


def main():
    parser = argparse.ArgumentParser(description="AssetLogic - IT Asset Lifecycle Manager")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="127.0.0.1",
                        help="127.0.0.1 keeps the app private to this computer (default)")
    parser.add_argument("--db", default=None, help="SQLite database file (default: data/assetlogic.db)")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    app = create_app(db_path=args.db)
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '') else args.host}:{args.port}"
    print(f"AssetLogic is running at {url}  (database: {app.config['DB_PATH']})")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    # threaded=False: one local user, one SQLite connection - simplest and safest.
    app.run(host=args.host, port=args.port, debug=False, threaded=False)


if __name__ == "__main__":
    main()
