#!/usr/bin/env python3
import json
import os
import re
import subprocess
import sys
from datetime import datetime, date
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

def get_user_data(username):
    if not username or not re.match(r'^[a-zA-Z0-9_.-]+$', username):
        return None
    try:
        subprocess.run(["id", username], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        return None

    exp_date_str = "2099-12-31"
    exp_br = "31/12/2099"
    days_left = 9999
    try:
        out = subprocess.check_output(["chage", "-l", username], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if "Account expires" in line or "Conta expira" in line:
                val = line.split(":", 1)[1].strip()
                if val.lower() not in ("never", "nunca", ""):
                    dt = datetime.strptime(val, "%b %d, %Y").date()
                    exp_date_str = dt.strftime("%Y-%m-%d")
                    exp_br = dt.strftime("%d/%m/%Y")
                    days_left = (dt - date.today()).days
                break
    except Exception:
        pass

    limit = 1
    for db_path in ("/root/usuarios.db", "/etc/MS-SSH-PLUS/usuarios.db"):
        if os.path.isfile(db_path):
            try:
                with open(db_path, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        parts = line.strip().split()
                        if len(parts) >= 2 and parts[0] == username:
                            limit = int(parts[1])
                            break
            except Exception:
                pass

    online = 0
    try:
        ps_out = subprocess.check_output(["ps", "-ef"], text=True, stderr=subprocess.DEVNULL)
        for line in ps_out.splitlines():
            if f"sshd: {username}" in line or ("dropbear" in line and username in line):
                online += 1
    except Exception:
        pass

    return {
        "username": username,
        "count_connections": online,
        "limit_connections": limit,
        "expiration_date": exp_br,
        "expiration_date_iso": exp_date_str,
        "expiration_days": days_left,
        "status": "ACTIVE" if days_left >= 0 else "EXPIRED"
    }

class CheckUserHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _extract_username(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        for key in ("username", "user", "login", "usuario"):
            if key in qs and qs[key]:
                return qs[key][0].strip()
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0].lower() in ("checkuser", "check", "user", "api"):
            return parts[-1].strip()
        if self.command == "POST":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8", errors="ignore")
                data = json.loads(raw) if raw.strip().startswith("{") else parse_qs(raw)
                for key in ("username", "user", "login", "usuario"):
                    val = data.get(key)
                    if isinstance(val, list) and val:
                        return val[0].strip()
                    if isinstance(val, str) and val.strip():
                        return val.strip()
            except Exception:
                pass
        return ""

    def do_GET(self):
        user = self._extract_username()
        info = get_user_data(user)
        if not info:
            self._send_json(404, {"error": "Usuario nao encontrado", "status": "INVALID"})
            return
        self._send_json(200, info)

    def do_POST(self):
        self.do_GET()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    server = HTTPServer(("0.0.0.0", port), CheckUserHandler)
    print(f"[MS SSH-PLUS] CheckUser Universal ativo na porta {port}", flush=True)
    server.serve_forever()
