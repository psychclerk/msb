' data.bas - files, JSON, CSV, SQLite and HTTP
' Run: abasic data.bas
'
' Demonstrates phase-2 and phase-5 features: typed file handles, JSON,
' CSV, parameterized SQLite queries with transactions, and HTTP.

' --- JSON round trip ---
DEFSTR payload
payload = "{\"name\": \"Amit\", \"age\": 25, \"tags\": [\"dev\", \"basic\"]}"

DEFDICT person
person = JSON.PARSE(payload)
PRINT "name: " + person["name"]
DEFINT ageValue
ageValue = person["age"]
PRINT "age + 1: " + STR$(ageValue + 1)
PRINT "serialized: " + JSON.STRINGIFY(person)

' --- CSV ---
DEFSTR csvPath
csvPath = "abasic_demo.csv"

DEFLIST rows
rows.ADD("name,age")
rows.ADD("Amit,25")
rows.ADD("Neha,30")
FILE.WRITE(csvPath, JOIN$(rows, "\n"))

DEFNUM savedRows
savedRows = CSV.READ(csvPath).COUNT
PRINT "csv rows: " + STR$(savedRows)

' --- SQLite with parameterized queries and a transaction ---
DEFDB database
database = DB.OPEN("abasic_demo.db")

database.EXECUTE("CREATE TABLE IF NOT EXISTS users (id INTEGER, name TEXT, age INTEGER)")

database.BEGIN()
database.EXECUTE("DELETE FROM users")
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 1, "Amit", 25)
database.EXECUTE("INSERT INTO users VALUES (?, ?, ?)", 2, "Neha", 30)
database.COMMIT()

DEFLIST result
result = database.QUERY("SELECT * FROM users WHERE age > ? ORDER BY id", 18)
DEFINT row
FOR row = 0 TO result.COUNT - 1
    PRINT result[row]["name"] + " is " + STR$(result[row]["age"])
NEXT

' --- HTTP (needs network access; wrapped in TRY) ---
TRY
    DEFSTR response
    response = HTTP.GET("https://example.com")
    PRINT "http status body length: " + STR$(STRLEN(response))
CATCH HttpException
    PRINT "network unavailable, skipping HTTP demo"
CATCH Exception
    PRINT "unexpected error"
ENDTRY

' --- cleanup (close the connection before deleting its file) ---
database.CLOSE()
FILE.DELETE(csvPath)
FILE.DELETE("abasic_demo.db")
PRINT "data demo done."
