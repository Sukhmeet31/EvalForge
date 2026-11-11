"""A tiny Playwright action bridge available only inside a no-network container."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from agent_actions import TARGET_ORIGIN, validate_action
from browser_target import serve_target

threading.Thread(target=serve_target, daemon=True).start()


def allowed(url):
    parsed = urlsplit(url)
    return parsed.scheme == 'http' and parsed.netloc == '127.0.0.1:8000'


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, args=['--disable-dev-shm-usage'])
    context = browser.new_context(service_workers='block', accept_downloads=False, viewport={'width': 1100, 'height': 780})
    context.route('**/*', lambda route: route.continue_() if allowed(route.request.url) else route.abort())
    page = context.new_page()
    context.on('page', lambda popup: popup.close())
    page.set_default_timeout(5000)

    class Bridge(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send(self, payload, status=200, media='application/json'):
            self.send_response(status)
            self.send_header('Content-Type', media)
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path == '/ready':
                return self.send(b'{"ready":true}')
            if self.path == '/screenshot':
                data = page.screenshot(type='png')
                if len(data) <= 1048576:
                    return self.send(data, media='image/png')
            self.send(b'{"error":"unavailable"}', 400)

        def do_POST(self):
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if self.path != '/action' or not 0 < size <= 16384:
                    raise ValueError()
                action = validate_action(json.loads(self.rfile.read(size)), 'browser')
                kind = action['type']
                if kind == 'navigate':
                    page.goto(action['url'], wait_until='domcontentloaded')
                elif kind == 'fill':
                    page.get_by_label(action['label'], exact=True).fill(action['value'])
                elif kind == 'click':
                    button = page.get_by_role('button', name=action['label'], exact=True)
                    (button if button.count() else page.get_by_role('link', name=action['label'], exact=True)).click()
                    page.wait_for_load_state('domcontentloaded')
                if not allowed(page.url):
                    raise ValueError()
                text = page.locator('body').inner_text()[:14000]
                self.send(json.dumps({'url': page.url, 'text': text}).encode())
            except Exception:
                self.send(b'{"error":"Action failed or target was blocked. Observe and use exact visible labels."}', 400)

    HTTPServer(('127.0.0.1', 9001), Bridge).serve_forever()
