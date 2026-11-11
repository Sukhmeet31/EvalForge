"""Original offline Contacts target. It contains no external services or accounts."""
import csv
import html
import io
import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

STATE = Path('/workspace/state.json')


class Contacts(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, body, status=200, content_type='text/html; charset=utf-8'):
        encoded = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(encoded)))
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        request = urlsplit(self.path)
        query = parse_qs(request.query)
        state = json.loads(STATE.read_text())
        team = query.get('team', [''])[0]
        edit = next((c for c in state['contacts'] if c['id'] == query.get('id', [''])[0]), {})
        self.page(state, team, edit)

    def page(self, state, team='', edit=None, error=''):
        esc = html.escape
        edit = edit or {}
        rows = [c for c in state['contacts'] if not team or c['team'] == team]
        fields = ''.join(f'<label>{label}<input name="{name}" value="{esc(edit.get(name, default), quote=True)}"></label>'
                         for label, name, default in [('Name', 'name', ''), ('Email', 'email', ''), ('Team', 'team', ''), ('Status', 'status', 'active')])
        table = ''.join('<tr>' + ''.join(f'<td>{esc(c[k])}</td>' for k in ('name', 'email', 'team', 'status')) +
                        f'<td><a href="/edit?id={esc(c["id"], quote=True)}">Edit {esc(c["name"])}</a></td></tr>' for c in rows)
        self.send(f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>EvalForge Contacts</title>
<style>body{{font:16px system-ui;max-width:960px;margin:40px auto;padding:20px;background:#f5f8fa;color:#183440}}label{{display:block;margin:12px 0}}input,button{{font:inherit;padding:8px;margin:4px}}table{{border-collapse:collapse}}td,th{{padding:10px;border-bottom:1px solid #ccc}}[role=alert]{{color:#a21b24}}</style>
<h1>Contacts</h1><p>Bundled offline task application</p><p role="alert">{esc(error)}</p>
<form method="post" action="/save"><input type="hidden" name="id" value="{esc(edit.get('id', ''), quote=True)}">{fields}<button>Save contact</button></form>
<form method="get" action="/"><label>Team filter<input name="team" value="{esc(team, quote=True)}"></label><button>Apply filter</button></form>
<table><thead><tr><th>Name</th><th>Email</th><th>Team</th><th>Status</th><th>Actions</th></tr></thead><tbody>{table}</tbody></table>
<form method="post" action="/export"><input type="hidden" name="team" value="{esc(team, quote=True)}"><button>Export filtered</button></form></html>''')

    def do_POST(self):
        size = int(self.headers.get('Content-Length', '0'))
        if not 0 < size <= 16384:
            return self.send('Invalid form size', 400)
        form = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode(), keep_blank_values=True).items()}
        state = json.loads(STATE.read_text())
        if self.path == '/export':
            rows = [c for c in state['contacts'] if not form.get('team') or c['team'] == form['team']]
            output = io.StringIO(newline='')
            writer = csv.DictWriter(output, fieldnames=['name', 'email', 'team', 'status'])
            writer.writeheader()
            writer.writerows({k: c[k] for k in writer.fieldnames} for c in rows)
            Path('/workspace/export.csv').write_text(output.getvalue())
            state['exports'].append({'team': form.get('team', ''), 'count': len(rows)})
        elif self.path == '/save':
            error = ''
            if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', form.get('email', '')):
                error = 'Enter a valid email address.'
            elif not form.get('name', '').strip() or not form.get('team', '').strip() or form.get('status') not in {'active', 'paused'}:
                error = 'Name, team, and an active or paused status are required.'
            if error:
                state['validation_errors'] += 1
                state['last_validation_error'] = error
                STATE.write_text(json.dumps(state))
                return self.page(state, edit=form, error=error)
            record = {k: form[k].strip() for k in ('name', 'email', 'team', 'status')}
            if form.get('id'):
                existing = next((c for c in state['contacts'] if c['id'] == form['id']), None)
                if existing is None:
                    return self.send('Contact not found', 404)
                existing.update(record)
            else:
                state['contacts'].append({'id': f'contact-{len(state["contacts"]) + 1}', **record})
        else:
            return self.send('Unknown action', 404)
        STATE.write_text(json.dumps(state))
        self.send_response(303)
        self.send_header('Location', '/')
        self.end_headers()


def serve_target():
    HTTPServer(('127.0.0.1', 8000), Contacts).serve_forever()
