import io
import os

import pytest

from abasic import RuntimeAbasicError, run_source


def run(code, args=None, cwd=None):
    import abasic.main as main_mod
    out = io.StringIO()
    prev = os.getcwd()
    if cwd:
        os.chdir(cwd)
    main_mod._script_dir = os.getcwd()
    try:
        interp = run_source(code, script_path="test.bas", out=out,
                            program_args=["test.bas"] + (args or []))
    finally:
        os.chdir(prev)
    return interp, out.getvalue()


@pytest.fixture()
def tmp_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


# ---------------------------------------------------------------- JSON

def test_json_round_trip(tmp_files):
    _, out = run(r"""
DEFSTR text
text = "{\"a\": 1, \"b\": [1, 2, 3], \"c\": {\"d\": \"x\"}}"
DEFDICT obj
obj = JSON.PARSE(text)
PRINT obj["a"]
DEFINT first
first = obj["b"][0]
PRINT first
PRINT obj["c"]["d"]
DEFSTR again
again = JSON.STRINGIFY(obj)
DEFDICT copy
copy = JSON.PARSE(again)
PRINT copy["b"][2]
""")
    assert out == "1\n1\nx\n3\n"


def test_json_parse_error(tmp_files):
    with pytest.raises(RuntimeAbasicError):
        run('DEFDICT d\nd = JSON.PARSE("{broken")\n')


# ---------------------------------------------------------------- CSV

def test_csv_write_read(tmp_files):
    _, out = run(r"""
DEFLIST rows
rows.ADD("name,age")
rows.ADD("Amit,25")
rows.ADD("Neha,30")
FILE.WRITE("t.csv", JOIN$(rows, "\n"))

DEFINT count
count = CSV.READ("t.csv").COUNT
PRINT count

DEFDICT firstRow
firstRow = CSV.READDICT("t.csv")[0]
PRINT firstRow["name"]

DEFLIST table
DEFLIST r1
DEFLIST r2
DEFLIST r3
r1.ADD("name")
r1.ADD("age")
r2.ADD("Amit")
r2.ADD("25")
r3.ADD("Neha")
r3.ADD("30")
table.ADD(r1)
table.ADD(r2)
table.ADD(r3)
CSV.WRITE("t2.csv", table)
PRINT CSV.READ("t2.csv")[1][0]
PRINT CSV.READ("t2.csv")[2][1]
""")
    assert out == "3\nAmit\nAmit\n30\n"


# ---------------------------------------------------------------- FILE/DIR

def test_file_read_write_exists_delete(tmp_files):
    _, out = run("""
FILE.WRITE("f.txt", "hello")
PRINT FILE.EXISTS("f.txt")
DEFSTR content
content = FILE.READ("f.txt")
PRINT content
PRINT FILE.SIZE("f.txt")
PRINT FILE.NAME("/tmp/f.txt")
PRINT FILE.EXTENSION("archive.tar.gz")

DEFFILE dataFile
OPENFILE dataFile, "f.txt", "READ"
DEFSTR line
line = dataFile.READLINE()
PRINT line
CLOSEFILE dataFile

DEFFILE outFile
OPENFILE outFile, "out.txt", "WRITE"
WRITEFILE outFile, "written"
outFile.CLOSE()
PRINT FILE.READ("out.txt")

FILE.DELETE("f.txt")
FILE.DELETE("out.txt")
PRINT FILE.EXISTS("f.txt")
""")
    assert out == "TRUE\nhello\n5\nf.txt\ngz\nhello\nwritten\nFALSE\n"


def test_file_not_found_exception(tmp_files):
    _, out = run("""
TRY
    DEFSTR content
    content = FILE.READ("missing.txt")
CATCH FileNotFoundException
    PRINT "no file"
CATCH Exception
    PRINT "other"
ENDTRY
""")
    assert out == "no file\n"


def test_file_copy_move(tmp_files):
    _, out = run("""
FILE.WRITE("a.txt", "data")
FILE.COPY("a.txt", "b.txt")
FILE.MOVE("b.txt", "c.txt")
PRINT FILE.READ("c.txt")
PRINT FILE.EXISTS("b.txt")
""")
    assert out == "data\nFALSE\n"


def test_dir_operations(tmp_files):
    _, out = run("""
DIR.CREATE("sub")
FILE.WRITE("sub/x.txt", "1")
DEFLIST entries
entries = DIR.LIST(".")
PRINT DIR.EXISTS("sub")
PRINT entries.INDEX("sub") >= 0
DIR.DELETE("sub")
PRINT DIR.EXISTS("sub")
""")
    assert out == "TRUE\nTRUE\nFALSE\n"


def test_binary_copy(tmp_files):
    import pathlib
    pathlib.Path("img.bin").write_bytes(b"\x00\x01\x02ABASIC")
    _, out = run("""
DEFBYTES imageData
imageData = FILE.READBYTES("img.bin")
FILE.WRITEBYTES("copy.bin", imageData)
DEFBYTES copied
copied = FILE.READBYTES("copy.bin")
PRINT STRLEN(STR$(imageData)) > 0
""")
    assert out == "TRUE\n"


# ---------------------------------------------------------------- STRING module

def test_string_module(tmp_files):
    _, out = run("""
PRINT STRING.REPEAT("ab", 3)
PRINT STRING.REVERSE("abc")
PRINT STRING.FORMAT("{0} has {1} items", "list", 3)
""")
    assert out == "ababab\ncba\nlist has 3 items\n"


def test_regex_module(tmp_files):
    _, out = run("""
PRINT REGEX.MATCH("\\d+", "123abc")
PRINT REGEX.FIND("\\d+", "abc123def")
DEFINT count
count = REGEX.FINDALL("\\d", "a1b2c3").COUNT
PRINT count
PRINT REGEX.REPLACE("\\d", "N", "a1b2")
""")
    assert out == "TRUE\n123\n3\naNbN\n"


def test_url_module(tmp_files):
    _, out = run("""
DEFDICT parts
parts = URL.PARSE("https://example.com:8443/path/page?q=1#top")
PRINT parts["scheme"]
PRINT parts["host"]
PRINT parts["port"]
PRINT parts["path"]
""")
    assert out == "https\nexample.com\n8443\n/path/page\n"


# ---------------------------------------------------------------- MATH/DATE

def test_math_module(tmp_files):
    _, out = run("""
PRINT MATH.PI > 3
PRINT MATH.FLOOR(2.7)
PRINT MATH.CEIL(2.1)
PRINT MATH.SQRT(9)
PRINT MATH.POW(2, 5)
PRINT MATH.MAX(3, 9)
""")
    assert out == "TRUE\n2\n3\n3.0\n32.0\n9\n"


def test_date_functions(tmp_files):
    _, out = run("""
DEFDATE birthday
birthday = DATE(2026, 12, 26)
PRINT FORMATDATE(birthday, "%d/%m/%Y")
DEFDATE later
later = DATEADD("days", 5, birthday)
PRINT FORMATDATE(later, "%d/%m/%Y")
DEFINT gap
gap = DATEDIFF("days", DATE(2026, 12, 26), DATE(2026, 12, 1))
PRINT gap
""")
    assert out == "26/12/2026\n31/12/2026\n25\n"


def test_now_and_today(tmp_files):
    _, out = run("""
DEFDATE today
today = TODAY()
DEFDATETIME stamp
stamp = NOW()
PRINT today <> NULL
PRINT stamp <> NULL
""")
    assert out == "TRUE\nTRUE\n"


# ---------------------------------------------------------------- TIMER/LOG

def test_timer_module(tmp_files, capsys):
    _, out = run("""
DEFNUM start
start = TIMER.SECONDS
PRINT TIMER.MILLIS >= 0
TIMER.RESET()
""")
    assert out == "TRUE\n"


def test_log_module(tmp_files, capsys):
    run('LOG.SETFILE("app.log")\nLOG.WARN "careful"\nLOG.INFO "info"\n')
    log_text = open("app.log").read()
    assert "careful" in log_text
    assert "info" in log_text


def test_config_module(tmp_files):
    _, out = run("""
CONFIG.SET("volume", 7)
DEFINT volume
volume = CONFIG.GET("volume")
PRINT volume
PRINT CONFIG.GET("missing", 99)
""")
    assert out == "7\n99\n"
    os.remove("abasic_config.json")


# ---------------------------------------------------------------- DB

def test_sqlite_flow(tmp_files):
    _, out = run("""
DEFDB database
database = DB.OPEN("test.db")
database.EXECUTE("CREATE TABLE IF NOT EXISTS users (id INTEGER, name TEXT)")
database.EXECUTE("INSERT INTO users VALUES (?, ?)", 1, "Amit")
database.EXECUTE("INSERT INTO users VALUES (?, ?)", 2, "Neha")

DEFLIST result
result = database.QUERY("SELECT * FROM users ORDER BY id")
PRINT result.COUNT
PRINT result[0]["name"]
PRINT result[1]["name"]

DEFINT changed
changed = database.EXECUTE("UPDATE users SET name = ? WHERE id = ?", "New", 2)
PRINT changed

DEFLIST young
young = database.QUERY("SELECT * FROM users WHERE id = ?", 1)
PRINT young[0]["name"]

database.CLOSE()
FILE.DELETE("test.db")
""")
    assert out == "2\nAmit\nNeha\n1\nAmit\n"


def test_sqlite_transactions_rollback(tmp_files):
    _, out = run("""
DEFDB database
database = DB.OPEN("tx.db")
database.EXECUTE("CREATE TABLE t (v INTEGER)")
database.BEGIN()
database.EXECUTE("INSERT INTO t VALUES (1)")
database.ROLLBACK()
DEFLIST rows
rows = database.QUERY("SELECT COUNT(*) AS n FROM t")
PRINT rows[0]["n"]
database.CLOSE()
FILE.DELETE("tx.db")
""")
    assert out == "0\n"


def test_sqlite_error_is_typed(tmp_files):
    _, out = run("""
DEFDB database
database = DB.OPEN("err.db")
TRY
    database.EXECUTE("SELECT nope FROM missing_table")
CATCH DatabaseException
    PRINT "database error caught"
ENDTRY
database.CLOSE()
FILE.DELETE("err.db")
""")
    assert out == "database error caught\n"


def test_blob_support(tmp_files):
    import pathlib
    blob = bytes(range(10))
    pathlib.Path("blob.bin").write_bytes(blob)
    _, out = run("""
DEFBYTES data
data = FILE.READBYTES("blob.bin")
DEFDB database
database = DB.OPEN("blobs.db")
database.EXECUTE("CREATE TABLE store (data BLOB)")
database.EXECUTE("INSERT INTO store VALUES (?)", data)
DEFLIST rows
rows = database.QUERY("SELECT data FROM store")
DEFBYTES back
back = rows[0]["data"]
PRINT TYPEOF(back)
PRINT back[0]
database.CLOSE()
FILE.DELETE("blobs.db")
""")
    assert out == "BYTES\n0\n"
