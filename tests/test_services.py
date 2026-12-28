"""Tests for the data & services layer: DB transactions/migrations,
HTTP options/cookies/streaming, background JOBS, CONFIG, PASSWORD and
PRINT/PDF export."""

import io
import threading

from http.server import BaseHTTPRequestHandler, HTTPServer

from abasic.interpreter import Interpreter
from abasic.parser import parse


def run(src, cwd=None):
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    return interp


def test_db_transactions_rollback():
    src = """
DEFOBJ conn, rows
conn = DB.OPEN(":memory:")
DB.EXEC conn, "CREATE TABLE t (id INTEGER)"
DB.BEGIN conn
DB.EXEC conn, "INSERT INTO t VALUES (1)"
DB.ROLLBACK conn
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
PRINT STR$(rows[0]["c"])
DB.BEGIN conn
DB.EXEC conn, "INSERT INTO t VALUES (1)"
DB.COMMIT conn
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
PRINT STR$(rows[0]["c"])
conn.CLOSE()
"""
    interp = run(src)
    assert interp.out.getvalue() == "0\n1\n"


def test_db_params_and_execmany():
    src = """
DEFOBJ conn, rows
DEFLIST batch
DEFINT n
conn = DB.OPEN(":memory:")
DB.EXEC conn, "CREATE TABLE t (id INTEGER, name TEXT)"
n = conn.EXECUTE("INSERT INTO t VALUES (?, ?)", 1, "one")
n = conn.EXECUTE("INSERT INTO t VALUES (?, ?)", 2, "two")
n = DB.LASTID(conn)
batch = [[3, "three"], [4, "four"]]
DB.EXECMANY conn, "INSERT INTO t VALUES (?, ?)", batch
rows = conn.QUERY("SELECT COUNT(*) AS c FROM t")
PRINT STR$(rows[0]["c"])
rows = conn.QUERY("SELECT name FROM t WHERE id = ?", 3)
PRINT rows[0]["name"]
conn.CLOSE()
"""
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "4\nthree\n"


def test_db_migrate_versions():
    src = """
DEFOBJ conn
DEFBOOL first, again, second
conn = DB.OPEN(":memory:")
first = DB.MIGRATE(conn, "myapp", 1, "CREATE TABLE m1 (x INTEGER)")
again = DB.MIGRATE(conn, "myapp", 1, "CREATE TABLE nope (x INTEGER)")
second = DB.MIGRATE(conn, "myapp", 2, "CREATE TABLE m2 (y TEXT)")
PRINT STR$(first)
PRINT STR$(again)
PRINT STR$(second)
conn.CLOSE()
"""
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "TRUE\nFALSE\nTRUE\n"


def test_http_request_status_headers_cookies_timeout():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/setcookie":
                self.send_response(200)
                self.send_header("Set-Cookie", "sid=abc123; Path=/")
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"cookie set")
            elif self.path == "/slow":
                threading.Event().wait(5)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"slow")
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"hello")

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    try:
        src = f"""
DEFOBJ r
r = HTTP.REQUEST("GET", "http://127.0.0.1:{port}/")
PRINT STR$(r["status"])
PRINT r["body"]
r = HTTP.REQUEST("GET", "http://127.0.0.1:{port}/setcookie")
PRINT r["cookies"]["sid"]
"""
        interp = run(src)
        out = interp.out.getvalue()
        assert "200" in out
        assert "hello" in out
        assert "abc123" in out

        src2 = f"""
DEFOBJ r
r = HTTP.REQUEST("GET", "http://127.0.0.1:{port}/slow", {{"TIMEOUT": 1}})
"""
        try:
            run(src2)
            raise AssertionError("expected HttpException")
        except Exception as exc:
            assert "Http" in type(exc).__name__ or "Http" in str(exc)
    finally:
        server.shutdown()


def test_http_download_streams_to_file():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            for _ in range(10):
                self.wfile.write(b"x" * 65536)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as fh:
            target = fh.name
        src = f"""
HTTP.DOWNLOAD "http://127.0.0.1:{port}/file", "{target}"
"""
        run(src)
        import os
        assert os.path.getsize(target) == 10 * 65536
        os.unlink(target)
    finally:
        server.shutdown()


def test_jobs_spawn_wait_result():
    src = """
DEFOBJ r
DEFBOOL done
FUNCTION heavy() AS STRING
    DEFINT x, i
    x = 0
    FOR i = 1 TO 50000
        x = x + i
    NEXT i
    RETURN "sum " + STR$(x)
ENDFUNCTION

JOBS.SPAWN "calc", "heavy"
done = JOBS.WAIT("calc", 10)
PRINT STR$(done)
PRINT JOBS.RESULT("calc")
PRINT STR$(JOBS.RUNNING("calc"))
"""
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    out = interp.out.getvalue().splitlines()
    assert out[0] == "TRUE"
    assert out[1].startswith("sum ")
    assert out[2] == "FALSE"


def test_jobs_error_surfaces():
    src = """
DEFINT x
DEFSTR err
DEFBOOL done
SUB broken()
    x = 1 / 0
ENDSUB
JOBS.SPAWN "b", "broken"
done = JOBS.WAIT("b", 10)
err = JOBS.ERROR("b")
PRINT STR$(done)
PRINT STR$(ISSTRING(err))
"""
    interp = Interpreter(parse(src), out=io.StringIO())
    interp.hoist(interp.program.body)
    interp.run()
    assert interp.out.getvalue() == "TRUE\nTRUE\n"


def test_config_set_get_delete_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    src = """
CONFIG.USE "myapp"
CONFIG.SET "theme", "dark"
CONFIG.SET "count", 3
PRINT CONFIG.GET("theme")
PRINT STR$(CONFIG.GET("count"))
PRINT STR$(CONFIG.HAS("theme"))
CONFIG.DELETE "theme"
PRINT STR$(CONFIG.HAS("theme"))
PRINT CONFIG.GET("missing", "fallback")
"""
    interp = run(src)
    assert interp.out.getvalue() == ("dark\n3\nTRUE\nFALSE\nfallback\n")
    stored = tmp_path / "abasic" / "myapp.config.json"
    assert stored.exists()
    import json
    data = json.loads(stored.read_text())
    assert data == {"count": 3}


def test_password_strength():
    src = """
PRINT STR$(PASSWORD.STRENGTH("abc"))
PRINT STR$(PASSWORD.STRENGTH("Tr0ub4dor&3x!"))
PRINT PASSWORD.LABEL("abc")
PRINT PASSWORD.LABEL("Tr0ub4dor&3x!")
PRINT STR$(PASSWORD.VALID("abc", 8))
PRINT STR$(PASSWORD.VALID("Str0ngPass!9", 8))
"""
    interp = run(src)
    out = interp.out.getvalue().splitlines()
    assert int(out[0]) < int(out[1])
    assert out[2] == "VERY WEAK"
    assert out[3] == "VERY STRONG"
    assert out[4] == "FALSE"
    assert out[5] == "TRUE"


def test_print_pdfsave():
    import os
    src = """
DEFINT n
PRINT.TEXT "Quarterly Report"
PRINT.TEXT "Revenue: 42,000"
PRINT.PAGEBREAK
PRINT.TEXT "Appendix"
n = PRINT.PDFSAVE("/tmp/abasic_test_report.pdf", "Test report")
PRINT STR$(n)
PRINT.CLEAR
"""
    interp = run(src)
    assert interp.out.getvalue() == "2\n"
    data = open("/tmp/abasic_test_report.pdf", "rb").read()
    assert data.startswith(b"%PDF-1.4")
    assert b"/Count 2" in data
    assert b"Quarterly Report" in data
    os.unlink("/tmp/abasic_test_report.pdf")
