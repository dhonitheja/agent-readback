"""Start the local monitor and open a browser after checking both endpoints."""
import argparse
import threading
import webbrowser

import httpx
from werkzeug.serving import make_server

from .monitor import create_app


def ready(url: str) -> bool:
    try:
        with httpx.Client(trust_env=False, timeout=2) as client:
            page = client.get(url)
            data = client.get(url + "runs")
            return (page.status_code == data.status_code == 200
                    and "Readback | Booking monitor" in page.text
                    and "refund_wrong" in data.json()["cases"] and isinstance(data.json()["runs"], list))
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    host = "127.0.0.1"
    url = f"http://{host}:8765/"
    if not args.check and ready(url):
        print("Readback already running at", url)
        if not args.no_browser:
            webbrowser.open(url)
        return
    app = create_app()
    try:
        server = make_server(host, 0 if args.check else 8765, app, threaded=True)
    except (OSError, SystemExit):
        print("Port 8765 unavailable. Selecting a free local port.")
        server = make_server(host, 0, app, threaded=True)
    url = f"http://{host}:{server.server_port}/"
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    if server.server_port == 8765 and not ready(url):
        print("Port 8765 did not respond. Switching to a free local port.")
        server.shutdown()
        server.server_close()
        server = make_server(host, 0, app, threaded=True)
        url = f"http://{host}:{server.server_port}/"
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
    try:
        if not ready(url):
            raise SystemExit("Dashboard HTTP check failed at " + url)
        print("Dashboard OK", url, flush=True)
        if args.check:
            return
        if not args.no_browser:
            webbrowser.open(url)
        print("Keep this window open. Press Ctrl+C to stop.", flush=True)
        while worker.is_alive():
            worker.join(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()


