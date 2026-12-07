#!/usr/bin/env python3
"""Does a real Chromium ask for /favicon.ico when the page declares no icon, and not when it declares an inline one?
Serves index.html and deletion.html taken from a JAR on a throw-away loopback server that records every path asked for."""
import http.server, json, sys, threading, zipfile
from playwright.sync_api import sync_playwright

CHROMIUM = '/opt/pw-browsers/chromium-1243/chrome-linux64/chrome'


def check(jar, label):
    with zipfile.ZipFile(jar) as archive:
        pages = {'/': archive.read('web/index.html'), '/deletion.html': archive.read('web/deletion.html')}
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            body = pages.get(self.path)
            if body is None:
                self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers(); return
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = 'http://127.0.0.1:%d' % server.server_address[1]
    result = {'jar': label, 'declares_an_icon': {path: b'rel="icon"' in body for path, body in pages.items()}}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROMIUM)
        context = browser.new_context()
        page = context.new_page()
        for path in ('/', '/deletion.html'):
            page.goto(base + path, wait_until='load')
            page.wait_for_timeout(1500)
        result['browser'] = browser.version
        browser.close()
    server.shutdown()
    result['paths_the_browser_asked_the_server_for'] = seen
    result['asked_for_favicon_ico'] = '/favicon.ico' in seen
    return result


if __name__ == '__main__':
    print(json.dumps([check(sys.argv[1], sys.argv[1].rsplit('/', 1)[-1]), check(sys.argv[2], sys.argv[2].rsplit('/', 1)[-1])], indent=1))
