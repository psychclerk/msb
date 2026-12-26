' hello.bas - console tour of the core language
' Run: abasic hello.bas

DEFSTR userName
DEFINT age, count, i
DEFNUM salary, total
DEFBOOL isActive

CONST APPNAME = "ABasic Demo"

userName = "Amit"
age = 25
salary = 2500.5
isActive = TRUE

PRINT "Welcome to " + APPNAME
PRINT "User: " + userName + ", age: " + STR$(age)

IF age >= 18 THEN
    PRINT "Adult"
ELSEIF age >= 13 THEN
    PRINT "Teenager"
ELSE
    PRINT "Child"
ENDIF

FUNCTION addNumbers(a AS INTEGER, b AS INTEGER) AS INTEGER
    RETURN a + b
ENDFUNCTION

FUNCTION greet(name AS STRING, message AS STRING = "Hello") AS STRING
    RETURN message + " " + name
ENDFUNCTION

DEFINT result
result = addNumbers(10, 20)
PRINT "10 + 20 = " + STR$(result)
PRINT greet(userName)

FOR i = 10 TO 1 STEP -2
    PRINT i
NEXT

count = 0
WHILE count < 3
    count = count + 1
ENDWHILE
PRINT "WHILE ran " + STR$(count) + " times"

DO
    count = count + 1
UNTIL count = 6
PRINT "DO/UNTIL left count at " + STR$(count)

DEFINT sum
sum = 0
FOR i = 1 TO 100
    sum = sum + i
    IF sum > 500 THEN
        EXIT FOR
    ENDIF
NEXT
PRINT "stopped counting at sum = " + STR$(sum)

' Lists
DEFLIST colors
colors.ADD("Red")
colors.ADD("Green")
colors.ADD("Blue")
colors[0] = "Yellow"
PRINT "first color: " + colors[0]
PRINT "colors: " + STR$(colors.COUNT)

' Dictionaries
DEFDICT user
user["name"] = userName
user["age"] = age
IF user.CONTAINS("age") THEN
    PRINT "age key present"
ENDIF

' Exceptions
TRY
    DEFINT zero
    zero = 0
    PRINT 10 / zero
CATCH DivisionByZeroException
    PRINT "caught: division by zero"
CATCH Exception
    PRINT "unexpected error"
FINALLY
    PRINT "FINALLY always runs"
ENDTRY

PRINT "done."
