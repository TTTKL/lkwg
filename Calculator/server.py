#!/usr/bin/env python3
"""Local server for 洛克王国精灵助手 - serves static files + save/load API for team data."""
import os, json, sys
from http.server import HTTPServer, SimpleHTTPRequestHandler

PORT = 5173
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Data', 'my_teams.json')
DATA_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Data', 'my_teams.js')

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        self.send_header('Access-Control-Allow-Origin', '*')
        super().end_headers()

    def do_POST(self):
        if self.path == '/api/save-teams':
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body)
                with open(DATA_FILE, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                with open(DATA_JS, 'w', encoding='utf-8') as f:
                    f.write('var _MY_TEAMS_RAW=' + json.dumps(data, ensure_ascii=False) + ';\n')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e)}).encode())
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    print(f'Server running at http://localhost:{PORT}')
    print(f'Team data file: {DATA_FILE}')
    HTTPServer(('', PORT), Handler).serve_forever()
