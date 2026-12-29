"""WSOCKET (RFC 6455 client) and HTTP.STREAM tests.

The server side is a minimal threading echo server implemented with the
stdlib socket module, so no network access or extra packages are needed.
"""

import base64
import hashlib
import http.server
import socket
import struct
import threading

import pytest

from abasic import Interpreter
from abasic.errors import AbasicError
from abasic.parser import parse

_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class WsEchoServer:
    def __init__(self):
        self._stop = threading.Event()
        self._srv = socket.socket()
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self.port = self._srv.getsockname()[1]
        self._srv.listen(4)
        self._srv.settimeout(0.1)
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handshake_and_echo,
                             args=(conn,), daemon=True).start()

    def _handshake_and_echo(self, conn):
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                data += chunk
            key = ""
            for line in data.decode("latin-1").split("\r\n"):
                if line.lower().startswith("sec-websocket-key:"):
                    key = line.split(":", 1)[1].strip()
            accept = base64.b64encode(hashlib.sha1(
                (key + _GUID).encode()).digest()).decode()
            conn.sendall((
                "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Accept: " + accept + "\r\n\r\n").encode())
            while True:
                op, payload = self._read_frame(conn)
                if op == 0x8:
                    conn.sendall(struct.pack("!BB", 0x88, 0))
                    return
                if op == 0x1:
                    out = b"echo:" + payload
                    conn.sendall(struct.pack("!BB", 0x81, len(out)) + out)
        except OSError:
            return

    @staticmethod
    def _read_frame(conn):
        hdr = conn.recv(2)
        if len(hdr) < 2:
            raise ConnectionError("closed")
        opcode = hdr[0] & 0x0F
        length = hdr[1] & 0x7F
        mask = conn.recv(4) if hdr[1] & 0x80 else None
        if length == 126:
            length = struct.unpack("!H", conn.recv(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", conn.recv(8))[0]
        payload = b""
        while len(payload) < length:
            payload += conn.recv(length - len(payload))
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return opcode, payload

    def close(self):
        self._stop.set()
        self._srv.close()


@pytest.fixture()
def ws_server():
    server = WsEchoServer()
    yield server
    server.close()


def make_interp(code):
    program = parse(code)
    interp = Interpreter(program, script_path="/tmp/prog.bas")
    interp.hoist(program.body)
    return interp


def test_wsocket_open_send_recv_close(ws_server):
    interp = make_interp("")
    ws = interp.modules["WSOCKET"]
    ws.command("OPEN", ["chat", f"ws://127.0.0.1:{ws_server.port}/echo"], 1)
    assert ws.call("OPENED", ["chat"], 1) is True
    ws.command("SEND", ["chat", "hello"], 1)
    assert ws.call("RECV", ["chat", 5], 1) == "echo:hello"
    ws.command("SEND", ["chat", "again"], 1)
    assert ws.call("RECV", ["chat", 5], 1) == "echo:again"
    ws.command("CLOSE", ["chat"], 1)
    assert ws.call("OPENED", ["chat"], 1) is False


def test_wsocket_recv_timeout_returns_null(ws_server):
    interp = make_interp("")
    ws = interp.modules["WSOCKET"]
    ws.command("OPEN", ["quiet", f"ws://127.0.0.1:{ws_server.port}/echo"], 1)
    assert ws.call("RECV", ["quiet", 0.3], 1) is None


def test_wsocket_unknown_and_duplicate_rejected(ws_server):
    interp = make_interp("")
    ws = interp.modules["WSOCKET"]
    with pytest.raises(AbasicError):
        ws.command("SEND", ["ghost", "x"], 1)
    ws.command("OPEN", ["dup", f"ws://127.0.0.1:{ws_server.port}/echo"], 1)
    with pytest.raises(AbasicError):
        ws.command("OPEN", ["dup", f"ws://127.0.0.1:{ws_server.port}/echo"],
                   1)
    ws.command("CLOSE", ["dup"], 1)
    with pytest.raises(AbasicError):
        ws.command("OPEN", ["dup", "ftp://bad.example"], 1)


def test_wsocket_count(ws_server):
    interp = make_interp("")
    ws = interp.modules["WSOCKET"]
    assert ws.call("COUNT", [], 1) == 0
    ws.command("OPEN", ["c", f"ws://127.0.0.1:{ws_server.port}/echo"], 1)
    assert ws.call("COUNT", [], 1) == 1
    ws.command("CLOSE", ["c"], 1)
    assert ws.call("COUNT", [], 1) == 0


class BigHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"z" * 150000
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture()
def http_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), BigHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def test_http_stream_calls_handler_per_chunk(http_server):
    port = http_server.server_address[1]
    program = parse(f'''
DEFINT calls
DEFINT total
DEFLIST sizes
SUB onChunk(c AS STRING, soFar AS INTEGER, t AS INTEGER)
    calls = calls + 1
    total = t
    sizes.ADD(STRLEN(c))
ENDSUB
''')
    interp = Interpreter(program, script_path="/tmp/prog.bas")
    interp.hoist(program.body)
    import abasic.ast_nodes as ast
    for stmt in program.body:
        if isinstance(stmt, (ast.FunctionDecl, ast.SubDecl, ast.ModuleDecl,
                             ast.ClassDecl, ast.EventDecl,
                             ast.AppEventDecl)):
            continue
        interp.exec_stmt(stmt, interp.global_scope)
    got = interp.modules["HTTP"].call(
        "STREAM", [f"http://127.0.0.1:{port}/big", "onChunk"], 1)
    assert got == 150000
    scope = interp.global_scope.vars
    assert scope["calls"] == 3
    assert scope["total"] == 150000
    assert scope["sizes"].items == [65536, 65536, 18928]


def test_http_stream_unknown_handler_rejected():
    interp = make_interp("")
    with pytest.raises(AbasicError):
        interp.modules["HTTP"].call("STREAM", ["http://127.0.0.1:1/x",
                                               "nosuch"], 1)
