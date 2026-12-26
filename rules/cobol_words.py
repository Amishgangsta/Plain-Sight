# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
"""COBOL word tables: the verbs, the words that end a statement, and the sentences looked up by a word."""
from phrases import P

VERBS = set("""ACCEPT ADD ALLOCATE ALTER CALL CANCEL CLOSE COMPUTE CONTINUE COPY DELETE DISPLAY DIVIDE ENTRY EVALUATE EXEC EXIT FREE GENERATE GO GOBACK IF INITIALIZE INITIATE INSPECT INVOKE MERGE MOVE MULTIPLY NEXT OPEN PERFORM
READ RELEASE REPLACE RETURN REWRITE SEARCH SET SORT START STOP STRING SUBTRACT TERMINATE UNSTRING WRITE""".split())
ENDERS = set("""END-ACCEPT END-ADD END-CALL END-COMPUTE END-DELETE END-DISPLAY END-DIVIDE END-EVALUATE END-IF END-MULTIPLY END-PERFORM END-READ END-RETURN END-REWRITE END-SEARCH END-START END-STRING END-SUBTRACT
END-UNSTRING END-WRITE END-XML END-JSON""".split())
# Words that can stand where a new statement or a part of one begins: operands stop before them.
BOUNDARY = VERBS | ENDERS | {"ELSE", "WHEN", "THEN"}

FIGURATIVE = {"SPACE": P("all spaces"), "SPACES": P("all spaces"), "ZERO": "0", "ZEROS": "0", "ZEROES": "0", "HIGH-VALUE": P("the highest possible characters"),
              "HIGH-VALUES": P("the highest possible characters"), "LOW-VALUE": P("empty bytes (low values)"), "LOW-VALUES": P("empty bytes (low values)"),
              "QUOTE": P("quotation marks"), "QUOTES": P("quotation marks"), "NULL": P("nothing (null)"), "NULLS": P("nothing (null)"), "TRUE": P("true"), "FALSE": P("false")}

# Registers the system fills in by itself.
REGISTERS = {"RETURN-CODE": P("the outcome code of the program"), "SQLCODE": P("the outcome code of the last database work"), "EIBCALEN": P("the size of the data handed to this program"),
             "EIBAID": P("the key the user pressed"), "EIBTRNID": P("the name of the current transaction"), "EIBDATE": P("today’s date"), "EIBTIME": P("the current time")}

# Built-in functions, by name and number of values.
FUNCTIONS = {
    ("TRIM", 1): "{0} without spaces around it", ("UPPER-CASE", 1): "{0} in capital letters", ("LOWER-CASE", 1): "{0} in small letters", ("REVERSE", 1): "{0} written backwards",
    ("LENGTH", 1): "the number of characters in {0}", ("BYTE-LENGTH", 1): "the size of {0}", ("NUMVAL", 1): "the number written in {0}", ("NUMVAL-C", 1): "the number written in {0}",
    ("CURRENT-DATE", 0): "the current date and time", ("MOD", 2): "{0} remainder after dividing by {1}", ("INTEGER-OF-DATE", 1): "the day number of the date {0}",
    ("DATE-OF-INTEGER", 1): "the date with the day number {0}", ("ABS", 1): "{0} without its sign", ("SQRT", 1): "the square root of {0}", ("INTEGER", 1): "{0} rounded down",
    ("INTEGER-PART", 1): "the whole part of {0}", ("RANDOM", 0): "a random number", ("WHEN-COMPILED", 0): "the date and time the program was built",
    ("TEST-NUMVAL", 1): "0 if {0} holds a valid number, otherwise where it goes wrong", ("TEST-NUMVAL-C", 1): "0 if {0} holds a valid number, otherwise where it goes wrong",
}

LEVEL_NOTES = {"WORKING-STORAGE": P("The data below is kept while the program runs"), "LOCAL-STORAGE": P("The data below is made anew every time the program is started"),
               "LINKAGE": P("The data below is handed over by whatever runs this program"), "FILE": P("The layout of the records in the files follows"),
               "SCREEN": P("The layout of the screens follows"), "REPORT": P("The layout of the reports follows"), "COMMUNICATION": P("The settings for messages follow")}

# What happens after a statement under its own condition: (words) -> sentence.
CONDITIONS = {("END",): "If there are no more records", ("NOT", "END"): "If a record was read", ("INVALID",): "If no record fits the key", ("NOT", "INVALID"): "If a record fits the key",
              ("SIZE",): "If the result is too big to fit", ("NOT", "SIZE"): "If the result fits", ("OVERFLOW",): "If there is not enough room", ("NOT", "OVERFLOW"): "If there was enough room",
              ("EXCEPTION",): "If it fails", ("NOT", "EXCEPTION"): "If it worked", ("END-OF-PAGE",): "If the end of the page is reached", ("NOT", "END-OF-PAGE"): "If the end of the page is not reached",
              ("DATA",): "If there is no data", ("NOT", "DATA"): "If there is data"}

OPEN_MODES = {"INPUT": "Open {0} to read from it", "OUTPUT": "Open {0} to write it anew, so that what it held is lost", "I-O": "Open {0} to read and change it", "EXTEND": "Open {0} to add to its end"}

ACCEPTED = {("DATE",): "Set {0} to today’s date (year, month, day)", ("DATE", "YYYYMMDD"): "Set {0} to today’s date (year, month, day)", ("DAY",): "Set {0} to the number of today in the year",
            ("DAY", "YYYYDDD"): "Set {0} to the number of today in the year", ("TIME",): "Set {0} to the current time", ("DAY-OF-WEEK",): "Set {0} to the number of the day of the week (1 is Monday)",
            ("COMMAND-LINE",): "Set {0} to what was typed after the program’s name"}

USAGES = {"COMP": "{0}, stored in binary", "COMP-4": "{0}, stored in binary", "COMP-5": "{0}, stored in binary", "BINARY": "{0}, stored in binary", "COMPUTATIONAL": "{0}, stored in binary",
          "COMPUTATIONAL-4": "{0}, stored in binary", "COMPUTATIONAL-5": "{0}, stored in binary", "COMP-3": "{0}, stored packed to save space", "COMPUTATIONAL-3": "{0}, stored packed to save space",
          "PACKED-DECIMAL": "{0}, stored packed to save space", "DISPLAY": None, "NATIONAL": "{0}, stored in a wide character set"}
ALONE = {"COMP-1": "a number with a floating point, in 4 bytes", "COMPUTATIONAL-1": "a number with a floating point, in 4 bytes", "COMP-2": "a number with a floating point, in 8 bytes",
         "COMPUTATIONAL-2": "a number with a floating point, in 8 bytes", "INDEX": "a position in a list", "FLOAT-SHORT": "a number with a floating point, in 4 bytes", "FLOAT-LONG": "a number with a floating point, in 8 bytes",
         "PROGRAM-POINTER": "the address of something in memory", "POINTER": "the address of something in memory",
         "PROCEDURE-POINTER": "the address of something in memory", "FUNCTION-POINTER": "the address of something in memory"}

# Signs and words that compare, and their opposites.
AGAINST = {"==": "!=", "!=": "==", ">": "<=", "<=": ">", "<": ">=", ">=": "<"}
CLASSES = {"OMITTED": ("{0} was left out by the caller", "{0} was not left out by the caller"), "NUMERIC": ("{0} holds a number", "{0} does not hold a number"), "ALPHABETIC": ("{0} holds only letters and spaces", "{0} does not hold only letters and spaces"),
           "ALPHABETIC-UPPER": ("{0} holds only capital letters and spaces", "{0} does not hold only capital letters and spaces"),
           "ALPHABETIC-LOWER": ("{0} holds only small letters and spaces", "{0} does not hold only small letters and spaces")}
SIGNS = {"POSITIVE": ">", "NEGATIVE": "<"}
RELATION_WORDS = {"=", "<", ">", "<=", ">=", "<>", "EQUAL", "EQUALS", "GREATER", "LESS", "NOT", "IS"}
PHRASE_STARTS = {"AT", "NOT", "ON", "INVALID", "SIZE", "OVERFLOW", "EXCEPTION", "END", "END-OF-PAGE", "EOP", "NO"}

# EXEC CICS: an option that only adds to what the command does.
CICS_EXTRAS = {
    "RESP": "{0}, putting the outcome code into {1}", "RESP2": "{0}, putting the second outcome code into {1}", "LENGTH": "{0}, with the length {1}", "KEYLENGTH": "{0}, with a key of length {1}",
    "DATALENGTH": "{0}, with the length {1}", "FLENGTH": "{0}, with the length {1}", "NOHANDLE": "{0}, without jumping away if it fails", "ERASE": "{0}, clearing the screen first",
    "FREEKB": "{0}, unlocking the keyboard", "ALARM": "{0}, sounding a beep", "CURSOR": "{0}, placing the cursor", "FRSET": "{0}, marking all fields as not yet changed",
    "DATAONLY": "{0}, sending only the data", "MAPONLY": "{0}, sending only the fixed parts", "UPDATE": "{0}, holding the record so that it can be changed",
    "GTEQ": "{0}, or the next higher key if there is none", "EQUAL": "{0}, with exactly that key", "NODUMP": "{0}, without saving a copy of the memory",
    "MAPSET": "{0}, from the set of screen forms {1}", "COMMAREA": "{0}, handing it {1}", "ABCODE": "{0}, using the code {1}", "DATESEP": "{0}, with {1} between the parts of the date",
    "TIMESEP": "{0}, with {1} between the parts of the time", "SYNCONRETURN": "{0}, keeping the other side’s changes when it comes back",
}

# Words the page colours as part of the language, besides the verbs.
KEYWORDS = set("""SECTION DIVISION PIC PICTURE VALUE VALUES OCCURS REDEFINES FILLER USING GIVING FROM TO INTO BY UNTIL VARYING THRU THROUGH TIMES AT END INVALID KEY NOT ON SIZE ERROR OF IN AND OR IS
WORKING-STORAGE LOCAL-STORAGE LINKAGE FILE FD SD SELECT ASSIGN ORGANIZATION ACCESS MODE STATUS PROGRAM-ID AUTHOR FUNCTION SPACES ZEROS ZERO TRUE FALSE OTHER ALSO ANY RUN PROGRAM SENTENCE DEPENDING
INDEXED USAGE COMP COMP-3 BINARY PACKED-DECIMAL THEN ELSE WHEN END-EXEC INPUT OUTPUT EXTEND I-O UPON ADVANCING ROUNDED REMAINDER CORRESPONDING DELIMITED TALLYING REPLACING CONVERTING""".split())

# Whole numbers whose size is in their name, in bytes.
SIZES = {"BINARY-CHAR": 1, "BINARY-SHORT": 2, "BINARY-LONG": 4, "BINARY-INT": 4, "BINARY-LONG-LONG": 8, "BINARY-DOUBLE": 8}

# What a screen option adds; {1} takes the value that follows it.
SCREEN_OPTIONS = {
    "HIGHLIGHT": "{0}, in bright letters", "LOWLIGHT": "{0}, in dim letters", "BLINK": "{0}, blinking", "REVERSE-VIDEO": "{0}, with the colours swapped", "UNDERLINE": "{0}, underlined",
    "SECURE": "{0}, without showing what is typed", "NO-ECHO": "{0}, without showing what is typed", "BEEP": "{0}, sounding a beep", "BELL": "{0}, sounding a beep",
    "FOREGROUND-COLOR": "{0}, with letters in the colour number {1}", "BACKGROUND-COLOR": "{0}, on the background colour number {1}",
    "TIMEOUT": "{0}, waiting at most {1} seconds", "TIME-OUT": "{0}, waiting at most {1} seconds",
    "AUTO-SKIP": "{0}, moving on as soon as the field is full", "AUTO": "{0}, moving on as soon as the field is full", "REQUIRED": "{0}, not accepting an empty answer", "UPDATE": "{0}, starting with what it already holds",
}

# The built-in functions, for programs that write them without the word FUNCTION.
INTRINSICS = frozenset("""ABS ACOS ANNUITY ASIN ATAN BYTE-LENGTH CHAR CONCATENATE COS CURRENT-DATE DATE-OF-INTEGER DAY-OF-INTEGER E EXP FACTORIAL INTEGER INTEGER-OF-DATE INTEGER-OF-DAY INTEGER-PART
LENGTH LOG LOG10 LOWER-CASE MAX MEAN MEDIAN MIDRANGE MIN MOD NUMVAL NUMVAL-C ORD ORD-MAX ORD-MIN PI PRESENT-VALUE RANDOM RANGE REM REVERSE SIN SQRT STANDARD-DEVIATION SUBSTITUTE SUM TAN
TEST-NUMVAL TRIM UPPER-CASE VARIANCE WHEN-COMPILED""".split())

# Working on a number bit by bit.
BITS = {"B-AND": "the bits that {0} and {1} both have", "B-OR": "the bits that {0} or {1} has", "B-XOR": "the bits that only one of {0} and {1} has",
        "B-SHIFT-L": "{0} with its bits moved {1} places to the left", "B-SHIFT-R": "{0} with its bits moved {1} places to the right"}
