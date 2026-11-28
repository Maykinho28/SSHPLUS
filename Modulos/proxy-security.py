#!/usr/bin/env python3
import socket
import select
import sys
import threading

BUFLEN = 65536
TIMEOUT = 10

class ProxySecurity(threading.Thread):
    def __init__(self, client_conn, target_host, target_port, status_msg):
        super().__init__(daemon=True)
        self.client = client_conn
        self.target_host = target_host
        self.target_port = target_port
        self.status_msg = status_msg.encode('utf-8')

    def run(self):
        remote = None
        try:
            self.client.settimeout(TIMEOUT)
            data = self.client.recv(BUFLEN)
            if not data:
                self.client.close()
                return

            first_line = data.split(b'\r\n', 1)[0].decode('latin1', errors='ignore')
            if any(m in first_line for m in ('HTTP/', 'GET ', 'POST ', 'HEAD ', 'OPTIONS ', 'CONNECT ')):
                resp = (
                    b"HTTP/1.1 200 Connection Established\r\n"
                    b"X-Proxy-Engine: MS-SSH-PLUS-SECURITY\r\n"
                    b"X-Content-Type-Options: nosniff\r\n"
                    b"X-Frame-Options: DENY\r\n"
                    b"Status: " + self.status_msg + b"\r\n\r\n"
                )
                self.client.sendall(resp)

            remote = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            remote.settimeout(TIMEOUT)
            remote.connect((self.target_host, self.target_port))
            self.relay(self.client, remote)
        except Exception:
            pass
        finally:
            try:
                self.client.close()
            except Exception:
                pass
            if remote:
                try:
                    remote.close()
                except Exception:
                    pass

    def relay(self, sock1, sock2):
        sockets = [sock1, sock2]
        while True:
            readable, _, exceptional = select.select(sockets, [], sockets, 30)
            if exceptional or not readable:
                break
            for s in readable:
                other = sock2 if s is sock1 else sock1
                try:
                    chunk = s.recv(BUFLEN)
                    if not chunk:
                        return
                    other.sendall(chunk)
                except Exception:
                    return

def serve(listen_port, target_host, target_port, status_msg):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('0.0.0.0', listen_port))
    srv.listen(128)
    print(f"[MS SSH-PLUS] Proxy - SECURITY ativo na porta {listen_port} -> {target_host}:{target_port}", flush=True)
    while True:
        conn, _ = srv.accept()
        ProxySecurity(conn, target_host, target_port, status_msg).start()

if __name__ == '__main__':
    if len(sys.argv) < 5:
        print("Uso: proxy-security.py <porta_escuta> <host_destino> <porta_destino> <status>")
        sys.exit(1)
    serve(int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4])
