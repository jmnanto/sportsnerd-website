"""Use the installed Chromium and Node CDP client against a local artifact only."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main():
    chrome = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
    chrome = chrome or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    root = Path(__file__).resolve().parents[2]
    directory = Path(os.environ.get("RESEARCH_DIST", root / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(directory))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), chrome, str(server.server_port)],
                           check=True, timeout=240 if os.environ.get("RESEARCH_ALL") else 120)
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
