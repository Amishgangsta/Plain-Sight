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
# ============================================================
"""The words of an SQL file, and its values and queries in plain sentences. No ready-made parser copes with the
dialects people mix, so PlainSight reads SQL itself: PostgreSQL, MySQL, SQL Server, Oracle, SQLite and DB2.
rules/sql.py builds on this and handles whole statements."""
import re
from phrases import BINARY, OPPOSITE, P, Phrase, apart, binary, call, closed, code, few, fitted, item, listed, one_line, q


class Stuck(ValueError):
    """The reader met something it does not know."""


class Token:
    __slots__ = ("kind", "text", "up", "line", "last", "start", "end", "inner")

    def __init__(self, kind, text, line, start, inner=None):
        self.kind, self.text, self.line, self.start, self.inner = kind, text, line, start, inner
        self.up = text.upper() if kind in ("word", "sign") else ""
        self.last, self.end = line + text.count("\n"), start + len(text)


# How the dialects give themselves away: (how much a find counts, pattern).
HINTS = {
    "tsql": ((20, r"^[ \t]*GO[ \t]*;?[ \t]*$"), (1, r"\[[A-Za-z]\w*\]\s+\[?[A-Za-z]|\[dbo\]|\bdbo\.|\bNVARCHAR\b|\bDECLARE\s+@|\bIDENTITY\s*\(\d|\bRAISERROR\b|\bNOCOUNT\b|\bsp_executesql\b|\bBEGIN\s+TRY\b|\]\.\[|\bNOLOCK\b")),
    "mysql": ((50, r"^[ \t]*DELIMITER\b"), (2, r"\bENGINE\s*=|\bAUTO_INCREMENT\b|\bDEFINER\s*=|\bSQL\s+SECURITY\b"), (1, r"`\w+`|^#|\bGROUP_CONCAT\b|\bUNSIGNED\b|\bHANDLER\s+FOR\b|\bIFNULL\b|^SOURCE\s+\S+\.sql\b")),
    "oracle": ((3, r"^@@?[\w./]+[ \t]*$|\bVARCHAR2\b|^[ \t]*(?:PROMPT|SPOOL|REM|REMARK|WHENEVER)\b|\bDBMS_\w+"), (1, r"\bNUMBER\s*\(|^/[ \t]*$|\bSYSDATE\b|%ROWTYPE\b|\bPACKAGE\s+(?:BODY\s+)?\w|\bPLS_INTEGER\b|\bNVL\s*\("), (5, r"^set\s+(?:define|echo|serveroutput|feedback|verify)\s")),
    "postgres": ((5, r"\$\w*\$|\bplpgsql\b|\bFROM\s+stdin\b|\bpg_catalog\b"), (1, r"::\w|\b(?:BIG)?SERIAL\b|^\\\w+|\bOWNER\s+TO\b|\bRETURNING\b|\bILIKE\b|\bpg_\w+")),
    "sqlite": ((3, r"\bAUTOINCREMENT\b|^[ \t]*PRAGMA\b|\bsqlite_\w+"),),
}
PLUS = r"(?:PROMPT|SPOOL|REM|REMARK|DESC|DESCRIBE|WHENEVER|DEFINE|UNDEFINE|COLUMN|COL|ACCEPT|VARIABLE|VAR|PAUSE|TTITLE|BTITLE|HOST|CLEAR|CONNECT|CONN|SHOW|EXIT|QUIT|START|BREAK|DISCONNECT|TIMING|SET(?!\s+(?:TRANSACTION|ROLE|CONSTRAINTS?)\b)[^=;\n]*$)"
# In front of what the machine itself runs: ! ls, $ dir
SHELL = r"[!$]\s"


def dialect_of(text):
    text = text[:300_000]
    counts = {d: sum(points * len(re.findall(p, text, re.M | re.I)) for points, p in some) for d, some in HINTS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else "any"


KINDS_OF_WORD = ("space", "word", "sign", "string", "name", "number", "comment", "var", "block", "dollar")


def token_pattern(dialect):
    plain = r"'[^']*(?:''[^']*)*'"
    slashed = r"'[^'\\]*(?:(?:\\.|'')[^'\\]*)*'"
    names = [r'"[^"]*(?:""[^"]*)*"', r"`[^`]*`", *([r"\[(?:[^\]\n]|\]\])+\]"] if dialect in ("tsql", "sqlite") else [])]
    if dialect == "mysql":
        names[0] = r"(?!)"
    return re.compile("|".join([
        r"(?P<space>[\s\ufeff\u00a0]+)", r"(?P<comment>--[^\n]*" + (r"|\#[^\n]*" if dialect == "mysql" else "") + ")", r"(?P<block>/\*)", r"(?P<dollar>\$(?:[A-Za-z_]\w*)?\$)",
        r"(?P<string>[nN]?[qQ]'(?:\[.*?\]|\{.*?\}|\(.*?\)|<.*?>|(?P<mark>[^\s\[{(<]).*?(?P=mark))'|[eE]" + slashed + "|(?:[NnBbXx]|[uU]&|_\\w+[ ]?)?" + (slashed + r'|"[^"\\]*(?:(?:\\.|"")[^"\\]*)*"' if dialect == "mysql" else plain) + ")",
        "(?P<name>" + "|".join(names) + ")", r"(?P<var>@@?[\w$#]+|:(?:'\w+'|\"\w+\")|(?<![:\w]):[A-Za-z_]\w*|\$\d+|\$\(\w+\)|&&?\w+\.?|\?)", r"(?P<number>0[xX][0-9a-fA-F]*|\d+(?:\.(?!\.)\d*)?(?:[eE][+-]?\d+)?|\.\d+)",
        r"(?P<word>[^\W\d][\w$#]*|\#\#?\w+)",
        r"(?P<sign><=>|->>|\#>>|\#>|->|=>|:=|::|\|\||<=|>=|<>|!=|\^=|\.\.|@>|<@|!~\*|~\*|!~|&&|\*\*|<<|>>|\+=|-=|\*=|/=|%=|[^\s\w])",
    ]), re.S)


def tokens(text, dialect, start=0, end=None, line=1, trouble=None):
    """The words and signs of the text. Comments are left out; the body of a function stands inside its own token."""
    pattern, end = token_pattern(dialect), len(text) if end is None else end
    out, at, first, stop = [], start, True, ";"
    trouble = [] if trouble is None else trouble
    fresh = True  # at the beginning of a statement
    opener = after = ""
    fresh_line = False  # only blank space between here and the beginning of the line
    while at < end:
        # Lines that are not SQL but orders to the program that runs the file.
        if at == start or text[at - 1] == "\n" or fresh_line:
            fresh_line = False
            stops = text.find("\n", at, end)
            stops = end if stops < 0 else stops
            whole = text[at:stops]
            bare = whole.strip()
            if re.fullmatch(r"GO(?:\s+\d+)?\s*;?", bare, re.I) and dialect in ("tsql", "any") or bare == "/" and dialect in ("oracle", "any"):
                out.append(Token("go", whole, line, at))
                at, fresh = stops, True
                continue
            m = re.match(r"DELIMITER\s+(\S+)", bare, re.I)
            if m:
                stop, at, fresh = m[1], stops, True
                out.append(Token("go", whole, line, stops - len(whole)))
                continue
            if fresh and (bare.startswith("\\") or dialect == "oracle" and re.match(PLUS + r"(?:\b|$)|@|" + SHELL, bare, re.I) or dialect == "mysql" and re.match(r"SOURCE\s", bare, re.I)):
                while whole.rstrip().endswith("-") and dialect == "oracle" and stops < end:  # goes on on the next line
                    more = text.find("\n", stops + 1, end)
                    stops = end if more < 0 else more
                    whole = text[at:stops]
                out.append(Token("order", whole, line, at))
                line += whole.count("\n")
                at = stops
                continue
        if text[at] == "\\" and dialect == "postgres" and re.match(r"\\[a-z]", text[at : at + 2]):  # an order at the end of a query: \gset
            stops = text.find("\n", at, end)
            stops = end if stops < 0 else stops
            out.append(Token("order", text[at:stops], line, at))
            at, fresh = stops, True
            continue
        if stop != ";" and text.startswith(stop, at):
            t = Token("sign", ";", line, at)
            out.append(t)
            at, fresh = at + len(stop), True
            continue
        m = pattern.match(text, at, end)
        kind = next(k for k in KINDS_OF_WORD if m[k] is not None) if m else None
        if kind is None or kind == "sign" and m[0] in "'\"`":  # a text that never ends
            trouble.append(line)
            stops = text.find("\n", at, end)
            stops = end if stops < 0 else stops
            out.append(Token("broken", text[at:stops], line, at))
            at = stops
            continue
        s = m[0]
        if kind == "word" and stop != ";" and stop in s:  # END$$
            s = s[: s.index(stop)]
        if kind == "sign" and s == "-" and dialect == "oracle" and (more := re.compile(r"-[ \t]*\n(?=\s*[,)'])").match(text, at, end)):
            kind, s = "space", more[0]  # a line that goes on, in the way of SQL*Plus
        if kind == "block":
            depth, i = 1, at + 2
            if text.startswith("/*!", at) and dialect == "mysql":  # code that only some versions of MySQL run
                stops = text.find("*/", at, end)
                stops = end if stops < 0 else stops
                begin = re.match(r"/\*!\d*", text[at:stops])[0]
                out += tokens(text, dialect, at + len(begin), stops, line, trouble)
                fresh = False
                line += text.count("\n", at, stops)
                at = min(end, stops + 2)
                continue
            while depth and i < end:
                a, b = text.find("/*", i, end) if dialect in ("postgres", "tsql") else -1, text.find("*/", i, end)
                if b < 0:
                    trouble.append(line)
                    out.append(Token("broken", text[at:end], line, at))
                    i = end
                elif 0 <= a < b:
                    depth, i = depth + 1, a + 2
                else:
                    depth, i = depth - 1, b + 2
            s = text[at:i]
        elif kind == "dollar":
            close = text.find(s, at + len(s), end)
            if close < 0:
                trouble.append(line)
                close = end
            whole = text[at : min(end, close + len(s))]
            body = opener in ("CREATE", "DO") and after in ("AS", "DO", "PLPGSQL", "SQL", "ATOMIC")
            inner = tokens(text, dialect, at + len(s), close, line, trouble) if body else None
            out.append(Token("body" if body else "string", whole, line, at, inner))
            s, after, fresh = whole, "", False
        elif kind not in ("space", "comment"):
            t = Token(kind, s, line, at)
            out.append(t)
            if fresh:
                opener = t.up
            fresh = s == ";" and stop == ";"
            if t.kind == "word":
                after = t.up
            if fresh and opener == "COPY" and after == "STDIN":  # the rows stand in the file itself, up to a line with \.
                close = re.compile(r"^\\\.[ \t]*$", re.M).search(text, at)
                stops = close.end() if close else end
                begin = text.find("\n", at, end) + 1 or end
                line += text.count("\n", at, begin)
                out.append(Token("data", text[begin:stops], line, begin))
                line += text.count("\n", begin, stops)
                at = stops
                continue
        fresh_line = kind == "space" and "\n" in s
        line += s.count("\n")
        at += len(s)
    return out


TYPES = {
    "INT": "whole number", "INTEGER": "whole number", "BIGINT": "large whole number", "SMALLINT": "small whole number", "TINYINT": "small whole number", "MEDIUMINT": "whole number", "INT2": "small whole number", "INT4": "whole number",
    "INT8": "large whole number", "SERIAL": "whole number that counts up by itself", "BIGSERIAL": "large whole number that counts up by itself", "SMALLSERIAL": "small whole number that counts up by itself", "PLS_INTEGER": "whole number",
    "BINARY_INTEGER": "whole number", "FLOAT": "number with decimals", "REAL": "number with decimals", "DOUBLE": "number with decimals", "BINARY_FLOAT": "number with decimals", "BINARY_DOUBLE": "number with decimals", "NUMBER": "number",
    "NUMERIC": "number", "DECIMAL": "number", "DEC": "number", "MONEY": "amount of money", "SMALLMONEY": "amount of money", "TEXT": "text", "NTEXT": "text", "CLOB": "long text", "NCLOB": "long text", "LONGTEXT": "long text",
    "MEDIUMTEXT": "long text", "TINYTEXT": "short text", "VARCHAR": "text", "VARCHAR2": "text", "NVARCHAR": "text", "NVARCHAR2": "text", "CHAR": "text", "NCHAR": "text", "CHARACTER": "text", "BPCHAR": "text", "CITEXT": "text", "STRING": "text",
    "SYSNAME": "name in the database", "DATE": "date", "TIME": "time", "TIMETZ": "time", "DATETIME": "date and time", "DATETIME2": "date and time", "SMALLDATETIME": "date and time", "DATETIMEOFFSET": "date and time with time zone",
    "TIMESTAMP": "date and time", "TIMESTAMPTZ": "date and time with time zone", "YEAR": "year", "INTERVAL": "span of time", "BOOLEAN": "yes or no", "BOOL": "yes or no", "BIT": "yes or no", "BLOB": "binary data", "LONGBLOB": "binary data",
    "MEDIUMBLOB": "binary data", "TINYBLOB": "binary data", "BYTEA": "binary data", "BINARY": "binary data", "VARBINARY": "binary data", "IMAGE": "binary data", "RAW": "binary data", "JSON": "JSON data", "JSONB": "JSON data",
    "XML": "XML data", "UUID": "unique id", "UNIQUEIDENTIFIER": "unique id", "ROWVERSION": "version mark", "RECORD": "one row", "CURSOR": "cursor", "TRIGGER": "trigger", "VOID": "nothing",
}
SIZED = {"text", "long text", "binary data"}
# Functions with words of their own: (how many values, words).
KNOWN = {
    ("SUM", 1): "the sum of {0}", ("AVG", 1): "the average of {0}", ("MIN", 1): "the smallest {0}", ("MAX", 1): "the largest {0}", ("ARRAY_AGG", 1): "a list of all {0}", ("JSON_AGG", 1): "a list of all {0}",
    ("GROUP_CONCAT", 1): "all {0} joined together", ("STRING_AGG", 2): "all {0} joined with {1} between them", ("LISTAGG", 2): "all {0} joined with {1} between them", ("LISTAGG", 1): "all {0} joined together",
    ("COALESCE", 2): BINARY["??"], ("IFNULL", 2): BINARY["??"], ("ISNULL", 2): BINARY["??"], ("NVL", 2): BINARY["??"], ("NULLIF", 2): "{0}, or nothing if it equals {1}",
    ("UPPER", 1): "{0} in capital letters", ("LOWER", 1): "{0} in small letters", ("UCASE", 1): "{0} in capital letters", ("LCASE", 1): "{0} in small letters",
    **{(n, 1): "the length of {0}" for n in ("LENGTH", "LEN", "CHAR_LENGTH", "CHARACTER_LENGTH")},
    ("TRIM", 1): "{0} without spaces around it", ("LTRIM", 1): "{0} without spaces in front", ("RTRIM", 1): "{0} without spaces behind", ("ABS", 1): "{0} without its minus sign",
    ("ROUND", 1): "{0} rounded", ("ROUND", 2): "{0} rounded to {1} decimals", ("FLOOR", 1): "{0} rounded down", ("CEIL", 1): "{0} rounded up", ("CEILING", 1): "{0} rounded up", ("POWER", 2): BINARY["**"], ("MOD", 2): BINARY["%"],
    **{(n, 0): "the current date and time" for n in ("NOW", "GETDATE", "SYSDATETIME", "GETUTCDATE", "SYSUTCDATETIME", "CURRENT_TIMESTAMP", "CLOCK_TIMESTAMP", "SYSDATE")},
    ("CURDATE", 0): "today’s date", ("CURRENT_DATE", 0): "today’s date", ("LAST_INSERT_ID", 0): "the number given to the last added row", ("SCOPE_IDENTITY", 0): "the number given to the last added row",
    ("LASTVAL", 0): "the number given to the last added row", ("RAND", 0): "a random number", ("RANDOM", 0): "a random number", ("NEWID", 0): "a new unique id", ("UUID", 0): "a new unique id", ("GEN_RANDOM_UUID", 0): "a new unique id",
    ("UUID_GENERATE_V4", 0): "a new unique id", ("YEAR", 1): "the year of {0}", ("MONTH", 1): "the month of {0}", ("DAY", 1): "the day of {0}", ("ROW_NUMBER", 0): "the number of the row", ("RANK", 0): "the rank", ("DENSE_RANK", 0): "the rank without gaps",
    ("LAG", 1): "the {0} of the previous row", ("LEAD", 1): "the {0} of the next row", ("FIRST_VALUE", 1): "the first {0}", ("LAST_VALUE", 1): "the last {0}", ("ERROR_MESSAGE", 0): "the message of the error", ("DATABASE", 0): "the current database",
    ("DB_NAME", 0): "the current database", ("CURRENT_DATABASE", 0): "the current database", ("OBJECT_ID", 1): "the object {0}", ("OBJECT_ID", 2): "the object {0}", ("NEXTVAL", 1): "the next number of {0}", ("CURRVAL", 1): "the current number of {0}",
    ("LEFT", 2): "the first {1} characters of {0}", ("RIGHT", 2): "the last {1} characters of {0}", ("CHARINDEX", 2): "the place of {0} in {1}", ("LOCATE", 2): "the place of {0} in {1}", ("INSTR", 2): "the place of {1} in {0}",
    ("REPLACE", 3): "{0} with {1} replaced by {2}",
}
BARE = {"CURRENT_TIMESTAMP": "the current date and time", "SYSDATE": "the current date and time", "SYSTIMESTAMP": "the current date and time", "LOCALTIMESTAMP": "the current date and time", "CURRENT_DATE": "today’s date", "CURRENT_TIME": "the current time",
        "CURRENT_USER": "the current user", "SESSION_USER": "the current user", "SQLERRM": "the message of the error", "SQLCODE": "the number of the error"}
VARS = {"@@ROWCOUNT": "the number of rows just affected", "@@IDENTITY": "the number given to the last added row", "@@ERROR": "the number of the last error", "@@FETCH_STATUS": "the result of the last fetch", "@@TRANCOUNT": "the number of open transactions",
        "@@SERVERNAME": "the name of the server", "@@VERSION": "the version of the server"}
OPPOSITE |= {a: b for x in (("{0} has no value", "{0} has a value"), ("{0} is one of {1}", "{0} is not one of {1}"), ("{0} is between {1} and {2}", "{0} is not between {1} and {2}"), ("{0} looks like {1}", "{0} does not look like {1}"),
                            ("{0} matches the pattern {1}", "{0} does not match the pattern {1}"), ("there is a row in {0}", "there is no row in {0}"), ("the query below finds a row", "the query below finds no row"), ("{0} exists", "{0} does not exist"), ("the last step found a row", "the last step found no row"))
             for a, b in (x, x[::-1])}
# Words that never are the name of a column or table, and end a value.
RESERVED = set("""SELECT FROM WHERE GROUP HAVING ORDER LIMIT OFFSET FETCH UNION INTERSECT EXCEPT MINUS JOIN INNER LEFT RIGHT FULL CROSS NATURAL ON USING AND OR NOT AS IS IN LIKE ILIKE BETWEEN WHEN THEN ELSE END CASE
SET VALUES INTO RETURNING BY ASC DESC NULLS LOOP DO BEGIN IF ELSIF ELSEIF WHILE FOR RETURN WINDOW OUTER APPLY INSERT UPDATE DELETE MERGE CREATE ALTER DROP DECLARE EXEC EXECUTE WITH OPTION CONNECT START ESCAPE COLLATE UNTIL QUALIFY LATERAL RLIKE REGEXP
PIVOT UNPIVOT TABLESAMPLE OVERLAPS SIMILAR GO PRINT FORCE IGNORE STRAIGHT_JOIN""".split())
NAMES_TOO = {"OFFSET", "START", "WINDOW", "PRINT", "CONNECT", "GO", "DO", "OPTION", "FORCE", "IGNORE", "APPLY", "MINUS", "LIMIT"}  # where a value is expected
# On a line of their own these begin the next statement, in files without semicolons.
NOT_SHORT = {"OPEN", "FETCH", "CLOSE", "DEALLOCATE", "GOTO", "THROW", "RAISERROR", "BREAK", "CONTINUE", "WAITFOR", "TRUNCATE", "USE", "GRANT", "REVOKE", "COMMIT", "ROLLBACK", "SAVE", "REVERT", "DBCC", "CALL"}
SIGNS = {"=": "==", "<>": "!=", "!=": "!=", "^=": "!=", "<=>": "==", "<": "<", ">": ">", "<=": "<=", ">=": ">=", "+": "+", "-": "-", "*": "*", "/": "/", "%": "%", "^": "**", "**": "**", "&": "&", "|": "|", "<<": "<<", ">>": ">>"}
LEVEL = {"OR": 1, "AND": 2, **dict.fromkeys(("=", "<>", "!=", "^=", "<=>", "<", ">", "<=", ">=", "IS", "IN", "LIKE", "ILIKE", "BETWEEN", "NOT", "RLIKE", "REGEXP", "SIMILAR", "~", "~*", "!~", "!~*", "@>", "<@", "OVERLAPS"), 4),
         "OPERATOR": 5, **dict.fromkeys(("||", "&", "|", "<<", ">>", "->", "->>", "#>", "#>>", "&&", "?"), 5), "+": 6, "-": 6, "*": 7, "/": 7, "%": 7, "DIV": 7, "MOD": 7, "^": 8, "**": 8}


class Bit:
    """A piece of a statement: its words, its lines, and what gets lines of its own below it."""

    def __init__(self, words, first, last, apart=(), inside=(), tag="Action"):
        self.words, self.first, self.last, self.apart, self.inside, self.tag = words, first, last, list(apart), list(inside), tag


class Values:
    """Reads values, conditions and queries. `i` is the place in the list of tokens."""

    def __init__(self, reading, dialect, list_of_tokens):
        self.r, self.dialect = reading, dialect
        self.t = list_of_tokens
        self.i = 0
        self.runs = {}  # where opening brackets that follow each other end
        self.guards = None  # blocks with a part for errors, by the place where they begin
        self.scopes = []  # short names of tables, innermost query last
        self.reads, self.changes, self.made, self.calls = {}, {}, set(), []
        self.routine = False
        self.done = Token("end", "", list_of_tokens[-1].last if list_of_tokens else 1, 0)

    # ---- Looking at the tokens ----
    @property
    def now(self):
        return self.t[self.i] if self.i < len(self.t) else self.done

    def ahead(self, k=1):
        return self.t[self.i + k] if self.i + k < len(self.t) else self.done

    def at(self, *words):
        return all(self.ahead(k).up == w for k, w in enumerate(words))

    def one(self, *words):
        return self.now.up in words

    def take(self, *words):
        if self.at(*words):
            self.i += len(words)
            return True
        return False

    def need(self, *words):
        if not self.take(*words):
            raise Stuck(self.now.text)

    def next(self):
        t = self.now
        self.i += 1
        return t

    def line(self):
        return self.now.line

    def before(self):
        """The line where what was read last ends."""
        return self.t[min(self.i, len(self.t)) - 1].last if self.i and self.t else 1

    def source(self, a, b=None):
        b = self.i if b is None else b
        part = self.t[a:b]
        return self.r.whole[part[0].start : part[-1].end] if part else ""

    def skip(self):
        """Go past a pair of brackets with everything in it."""
        self.need("(")
        depth = 1
        while depth:
            t = self.next()
            if t is self.done:
                raise Stuck(")")
            depth += (t.up == "(") - (t.up == ")")

    def bit(self, start, words, tag="Action", inside=()):
        """What was read since the token `start`, with the parts of it that get lines of their own."""
        apart, self.r.later = self.r.later, []
        return Bit(words, self.t[start].line, max(self.t[start].line, self.before()), apart, inside, tag)

    def put(self, bit, steps, last=None):
        self.r.later = list(bit.apart)
        first = bit.inside[0].first if bit.inside else None
        steps.add(bit.tag, bit.words, (bit.first, max(bit.last, last or 0)), (first, first) if first else None)
        if bit.inside:
            with steps.inside():
                for b in bit.inside:
                    self.put(b, steps)
            self.r.cover(max(bit.last, last or 0), max(bit.last, last or 0))

    # ---- Names ----
    def is_name(self, t=None):
        t = t or self.now
        return t.kind in ("name", "var") or t.kind == "word" and t.up not in RESERVED

    @staticmethod
    def plain(t):
        return t.text[1:-1].replace('""', '"').replace("]]", "]") if t.kind == "name" else t.text

    def name(self):
        """A name with the names in front of it: shop.film.title"""
        if self.now.kind not in ("word", "name", "var"):
            raise Stuck(self.now.text)
        parts = [self.plain(self.next())]
        while self.now.text in (".", "..") and (self.ahead().kind in ("word", "name", "var") or self.ahead().text in (".", "*")):
            if self.ahead().text == "*":
                break
            if self.next().text == ".." or self.now.text == ".":
                if self.now.text == ".":
                    self.next()
                parts.append("")
            parts.append(self.plain(self.next()))
        if self.now.text == "%" and self.ahead().up in ("TYPE", "ROWTYPE", "FOUND", "NOTFOUND", "ISOPEN", "ROWCOUNT") and self.ahead().start == self.now.end:
            self.i += 1
            parts[-1] += "%" + self.next().text
        if self.now.text == "@" and self.dialect == "oracle":  # a table in another database
            self.i += 1
            parts[-1] += "@" + self.name()
        return ".".join(parts)

    def resolve(self, name):
        """The same name with the table in place of its short name."""
        first, dot, rest = name.partition(".")
        for scope in reversed(self.scopes):
            if dot and first.lower() in scope:
                return scope[first.lower()] + dot + rest
        return name

    def short_names(self):
        """The short names given to tables in the query that starts here: FROM film f JOIN actor AS a."""
        found, depth, i, ready = {}, 0, self.i, False
        while i < len(self.t):
            t = self.t[i]
            if t.up == "(":
                depth += 1
            elif t.up == ")":
                depth -= 1
                if depth < 0:
                    break
            elif depth == 0 and (t.up == ";" or t.kind == "go" or t.up in ("UNION", "INTERSECT", "EXCEPT", "MINUS") or t.up == "SELECT" and i > self.i + 1):
                break
            if depth == 0 and (t.up in ("FROM", "JOIN", "UPDATE", "INTO", "USING", "APPLY") or t.up == "," and ready):
                ready = ready or t.up in ("FROM", "UPDATE", "USING")
                kept, self.i = self.i, i + 1
                while self.one("ONLY", "LATERAL"):
                    self.i += 1
                try:
                    name = self.name() if self.is_name() else None
                    if name and not self.at("("):
                        self.take("AS")
                        if self.is_name() and self.now.kind != "var" and not (self.now.up in NOT_SHORT and self.now.line > self.before()):
                            found.setdefault(self.plain(self.now).lower(), []).append(name)
                            self.i += 1
                        i = self.i - 1
                except Stuck:
                    pass
                self.i = kept
            elif depth == 0 and t.up in ("WHERE", "SET", "GROUP", "ORDER", "HAVING"):
                ready = False
            i += 1
        tables = [n[0] for n in found.values()]
        return {k: v[0] for k, v in found.items() if tables.count(v[0]) == 1}

    # ---- Values ----
    def converted(self, words, kind):
        words = self.group(words) if isinstance(words, Phrase) and words.key in COMPOUND else words
        return P("{0} converted to {1}", *fitted("{0} converted to {1}", (words, kind)))

    def group(self, words):
        return P("({0})", words)

    def bare(self, words):
        """Without the brackets around it."""
        while isinstance(words, Phrase) and words.key == "({0})":
            words = words.parts[0]
        return words

    def opposite(self, words):
        inner = self.bare(words)
        if isinstance(inner, Phrase) and inner.key in OPPOSITE:
            return P(OPPOSITE[inner.key], *inner.parts)
        return P("not ({0})", inner)

    def value(self, least=1):
        if self.take("NOT"):
            left = self.opposite(self.value(4))
        else:
            left = self.first()
        while True:
            left_level = LEVEL.get(self.now.up)
            if left_level is None or left_level < least or self.now.up == "NOT" and self.ahead().up not in ("IN", "LIKE", "ILIKE", "BETWEEN", "RLIKE", "REGEXP", "SIMILAR"):
                return left
            op = self.now.up
            if op == "OPERATOR":  # PostgreSQL: OPERATOR(pg_catalog.+)
                start = self.i
                self.i += 1
                self.skip()
                inner = self.t[start : self.i]
                self.t[start : self.i] = [inner[-2]]
                self.runs.clear()
                self.guards = None
                self.i = start
                op = self.now.up
                left_level = LEVEL.get(op, 5)
            if op == "?" and self.now.kind == "var":
                return left
            if op in ("OR", "AND"):
                self.i += 1
                right = self.value(left_level + 1)
                if op == "OR":  # "a, or (b and c)" must not read as "(a or b) and c"
                    left, right = (self.group(x) if isinstance(x, Phrase) and x.key == BINARY["and"] else x for x in (left, right))
                left = P(BINARY[op.lower()], closed(left), right)
            elif left_level == 4:
                left = self.compare(apart(left), op)
            else:
                left = self.combine(closed(left), op, left_level)

    def combine(self, left, op, level):
        self.i += 1
        right = self.value(level + (op not in ("^", "**")))
        if op == "||" and self.dialect != "mysql":
            return P("{0} joined with {1}", left, right)
        if op == "||":
            return P(BINARY["or"], left, right)
        if op == "&&":
            return P(BINARY["and"], left, right) if self.dialect == "mysql" else P("{0} overlaps {1}", left, right)
        if op in ("->", "->>", "#>", "#>>"):
            return item(right, left)
        if op == "?":
            return P(BINARY["key"], right, left)
        if op == "DIV":
            return P(BINARY["//"], left, right)
        return binary(SIGNS.get(op, "%" if op == "MOD" else op), left, right)

    def compare(self, left, op):
        self.i += 1
        turned = op == "NOT"
        if turned:
            op = self.next().up
            if op not in ("IN", "LIKE", "ILIKE", "BETWEEN", "RLIKE", "REGEXP", "SIMILAR"):
                raise Stuck(op)
        if op == "IS":
            turned = self.take("NOT")
            if self.take("DISTINCT", "FROM"):
                return binary("==" if turned else "!=", left, self.value(5))
            if self.take("NULL"):
                exists = isinstance(left, Phrase) and left.key == "the object {0}"
                words = P("{0} does not exist", left.parts[0]) if exists else P("{0} has no value", left)
            elif self.one("TRUE", "FALSE", "UNKNOWN"):
                word = self.next().up
                words = P("{0} has no value", left) if word == "UNKNOWN" else P("{0} is true", left)
                turned ^= word == "FALSE"
            else:
                words = P("{0} is {1}", left, code(self.next().text))
        elif op == "IN":
            words = self.within(left)
        elif op == "BETWEEN":
            self.take("SYMMETRIC") or self.take("ASYMMETRIC")
            low = self.value(5)
            self.need("AND")
            words = P("{0} is between {1} and {2}", left, low, self.value(5))
        elif op in ("LIKE", "ILIKE"):
            words = self.like(left)
            if op == "ILIKE":
                words = P("{0}, ignoring capitals", self.opposite(words) if turned else words)
                turned = False
        elif op in ("RLIKE", "REGEXP", "SIMILAR", "~", "~*", "!~", "!~*"):
            self.take("TO")
            words = P("{0} matches the pattern {1}", left, self.value(5))
            words = self.opposite(words) if op[0] == "!" else words
            words = P("{0}, ignoring capitals", words) if op.endswith("*") else words
        elif op in ("@>", "<@", "OVERLAPS"):
            right = self.value(5)
            words = P("{0} contains {1}", *((left, right) if op == "@>" else (right, left))) if op != "OVERLAPS" else P("{0} overlaps {1}", left, right)
        else:
            if self.one("ANY", "SOME", "ALL") and self.ahead().up == "(":
                every = self.next().up == "ALL"
                right = P("every one of {0}" if every else "one of {0}", self.first())
            else:
                right = self.value(5)
            if op == "=" and isinstance(right, Phrase) and right.key == "nothing (null)" and self.dialect != "tsql":
                pass
            words = binary(SIGNS[op], left, right)
        return self.opposite(words) if turned else words

    def within(self, left):
        if not self.at("("):
            return P("{0} is in {1}", left, self.value(5))
        if self.query_follows(1):
            return P("{0} is in {1}", left, self.first())
        self.need("(")
        found = self.many(lambda: self.value(), ")")
        self.need(")")
        return P("{0} is one of {1}", left, few(found, 8))

    def like(self, left):
        t = self.now
        pattern = self.value(5)
        if self.take("ESCAPE"):
            self.value(5)
            return P("{0} looks like {1}", left, pattern)
        text = self.string(t) if t.kind == "string" and pattern == self.quoted(t) else None
        inner = text.strip("%") if text else ""
        if not inner or re.search(r"[%_\[\]\\]", inner):
            return P("{0} looks like {1}", left, pattern)
        words = {(False, True): "{0} starts with {1}", (True, False): "{0} ends with {1}", (True, True): "{0} contains {1}", (False, False): "{0} equals {1}"}[text[0] == "%", text[-1] == "%"]
        return P(words, left, q(inner))

    def string(self, t):
        text = re.sub(r"^(?:[A-Za-z&_]\w*\s?)(?=['\"])|^[nN]?[qQ](?=')", "", t.text)
        if t.text[:1] == "$":
            return re.sub(r"^\$\w*\$|\$\w*\$$", "", t.text)
        return text[1:-1].replace("''", "'")

    def quoted(self, t):
        text = self.string(t)
        return q(text) if text else P("an empty text")

    def many(self, one, *ends):
        found = []
        while not self.one(*ends):
            found.append(one())
            if not self.take(","):
                break
        return found

    def query_follows(self, k=0):
        """Whether a query stands here, perhaps inside more brackets."""
        first = at = self.i + k
        while at < len(self.t) and self.t[at].up == "(":
            if at in self.runs:  # already known where these brackets end
                break
            at += 1
        new, at = at, self.runs.get(at, at)
        if new - first > 3:
            self.runs.update(dict.fromkeys(range(first, new), at))
        k = at - self.i
        return self.ahead(k).up in ("SELECT", "WITH") or self.ahead(k).up == "VALUES" and self.ahead(k + 1).up == "("

    def first(self):
        """The smallest whole value, with what is written directly behind it."""
        left = self.smallest()
        while True:
            t = self.now
            if t.up == "::":
                self.i += 1
                kind = self.type()
                left = left if self.literal else self.converted(left, kind)
            elif t.up == "[" and self.dialect != "tsql":
                self.i += 1
                inner = self.value() if not self.at(":") else P("nothing")
                if self.take(":"):
                    inner = P("{0} to {1}", inner, self.value() if not self.at("]") else P("nothing"))
                self.need("]")
                left = item(inner, left)
            elif t.up == "." and self.ahead().up == "*":
                self.i += 2
                left = P("every column of {0}", left)
            elif t.up == "." and self.ahead().kind in ("word", "name"):
                self.i += 1
                name = self.name()
                left = P("{1} of {0}", left, call(name, None, self.arguments()) if self.at("(") else name)
            elif self.at("AT", "TIME", "ZONE"):
                self.i += 3
                left = P("{0} in the time zone {1}", left, self.smallest())
            elif t.up == "COLLATE":
                self.i += 1
                left = P("{0} (compared by the rules of {1})", left, self.name())
            elif t.up == "(" and self.ahead().up == "+" and self.ahead(2).up == ")":
                self.i += 3
                left = P("{0} (if there is one)", left)
            else:
                return left

    literal = False  # whether the value read last is written out, so that its type goes without saying

    def smallest(self):
        t, start = self.now, self.i
        self.literal = False
        if t.kind == "number":
            self.i += 1
            return t.text
        if t.kind == "string":
            self.i += 1
            while self.now.kind == "string" and self.dialect in ("mysql", "postgres"):
                self.i += 1
            self.literal = True
            return self.quoted(t)
        if t.kind == "var":
            if t.text.upper() in VARS:
                self.i += 1
                return P(VARS[t.text.upper()])
            name = self.name()
            if self.take(":="):
                return P("{0} (now set to {1})", name, self.value())
            if self.at("(") and "." in name:  # a method of an XML value
                of, _, does = name.rpartition(".")
                return call(does, of, self.arguments())
            return name
        if t.up in ("-", "+", "~"):
            self.i += 1
            if t.up == "-" and self.now.kind == "number":
                return "-" + self.next().text
            inner = self.value(8)
            return {"-": P("minus {0}", inner), "+": inner, "~": P("{0} with all bits flipped", inner)}[t.up]
        if t.up == "*":
            self.i += 1
            return P("every column")
        if t.up == "(":
            if self.query_follows():
                kept, later, scopes = self.i, list(self.r.later), list(self.scopes)
                try:
                    return self.query_value()
                except Stuck:  # ((SELECT …) = 1 AND …) only begins with a query
                    if self.t[kept + 1].up != "(":
                        raise
                    self.i, self.r.later, self.scopes = kept, later, scopes
            self.i += 1
            parts = self.many(self.value, ")")
            self.need(")")
            if len(parts) != 1:
                return P("the group {0}", listed(parts))
            return self.group(parts[0]) if isinstance(parts[0], Phrase) and parts[0].key in COMPOUND else parts[0]
        if t.up == "CASE":
            return self.case()
        if t.kind == "word":
            special = getattr(self, "say_" + t.up.lower(), None)
            if special and (t.up not in ("CAST", "TRY_CAST", "CONVERT", "TRY_CONVERT", "EXTRACT", "COUNT", "EXISTS", "SUBSTRING", "TRIM", "POSITION", "INTERVAL") or self.ahead().up == "(" or t.up == "INTERVAL" and self.ahead().up != ","):
                kept = self.i
                self.i += 1
                try:
                    return special()
                except Stuck:
                    if t.up not in ("TRIM", "SUBSTRING", "CONVERT", "INTERVAL", "PRIOR", "DATE", "TIME", "TIMESTAMP"):
                        raise
                    self.i = kept
            if t.up == "FOUND" and self.dialect == "postgres" and not self.ahead().up == ".":
                self.i += 1
                return P("the last step found a row")
            if t.up in BARE and not self.ahead().up == ".":
                self.i += 1
                if self.take("("):
                    if self.now.kind == "number":
                        self.i += 1
                    self.need(")")
                return P(BARE[t.up])
        if not self.is_name() and t.up not in NAMES_TOO and not (t.kind == "word" and self.ahead().up == "(" and t.up in ("LEFT", "RIGHT", "REPLACE", "IF", "INSERT", "VALUES", "SET", "IS")):
            raise Stuck(t.text)
        name = self.name()
        if self.now.kind == "string" and self.i == start + 1 and t.kind == "word" and t.up in TYPES:  # DATE '2024-01-01'
            self.literal = True
            return self.quoted(self.next())
        if self.at("(") and not (self.ahead().up == "+" and self.ahead(2).up == ")"):
            return self.called(name, start)
        if self.at("=>"):
            self.i += 1
            return P("{0} set to {1}", name, self.value())
        return self.resolve(name)

    def arguments(self):
        self.need("(")
        self.take("DISTINCT") or self.take("ALL") or self.take("VARIADIC")
        args = self.many(self.argument, ")")
        self.need(")")
        return args

    def argument(self):
        if self.query_follows() and not self.at("("):
            return self.query_value(False)
        if self.is_name() and self.ahead().up == ":=":
            name = self.next().text
            self.i += 1
            return P("{0} set to {1}", name, self.value())
        words = self.value()
        if self.one("COLUMNS", "PASSING") or self.at("ON", "OVERFLOW"):
            start = self.i
            while not self.at(")"):
                self.skip() if self.at("(") else self.next() if self.now is not self.done else self.need(")")
            return P("{0} with the setting {1}", words, code(self.source(start)))
        if self.take("USING"):
            return self.converted(words, self.name())
        if self.at("ORDER", "BY"):
            self.i += 2
            words = P("{0}, in the order of {1}", words, listed(self.many(self.sorted, ")", "SEPARATOR")))
        if self.take("SEPARATOR"):
            words = P("{0}, with {1} between them", words, self.value())
        if self.take("AS"):
            words = P("{0} as {1}", words, self.name())
        if self.one("RETURNING", "ERROR", "ABSENT") or self.at("NULL", "ON"):
            while not self.one(")", ","):
                self.next()
        return words

    def called(self, name, start):
        bare = name.rsplit(".", 1)[-1].upper()
        different = self.ahead().up == "DISTINCT"
        args = self.arguments()
        args = [self.group(a) if isinstance(a, Phrase) and a.key in COMPOUND else a for a in args]
        known = KNOWN.get((bare, len(args)))
        if known:
            words = P(known, *fitted(known, args))
        elif bare in ("COALESCE", "CONCAT") and len(args) > 1:
            words = closed(args[0])
            for a in map(closed, args[1:]):
                words = P(BINARY["??"] if bare == "COALESCE" else "{0} joined with {1}", words, a)
        elif bare == "GROUP_CONCAT" and args:
            words = P("all {0} joined together", listed(args))
        else:
            words = call(name, None, args)
            self.calls.append((name, len(args), self.t[start].line))
        if different:
            words = P("{0}, without repeats", words)
        return self.over(words)

    def over(self, words):
        """What may stand behind a function that looks at many rows."""
        if self.take("WITHIN", "GROUP"):
            self.need("(")
            self.need("ORDER", "BY")
            words = P("{0}, in the order of {1}", words, listed(self.many(self.sorted, ")")))
            self.need(")")
        if self.take("FILTER"):
            self.need("(")
            self.need("WHERE")
            words = P("{0}, counting only rows where {1}", words, self.value())
            self.need(")")
        if self.at("IGNORE", "NULLS") or self.at("RESPECT", "NULLS"):
            self.i += 2
        if self.take("OVER"):
            if not self.take("("):
                return P("{0}, over the window {1}", words, self.name())
            words = self.window(words)
            self.need(")")
        return words

    def window(self, words):
        if self.is_name() and not self.one("PARTITION", "ORDER", "ROWS", "RANGE", "GROUPS"):
            words = P("{0}, over the window {1}", words, self.name())
        if self.take("PARTITION", "BY"):
            words = P("{0}, separately for each {1}", words, listed(self.many(self.value, ")", "ORDER")))
        if self.take("ORDER", "BY"):
            words = P("{0}, in the order of {1}", words, listed(self.many(self.sorted, ")", "ROWS", "RANGE", "GROUPS")))
        if self.one("ROWS", "RANGE", "GROUPS"):
            start = self.i
            while not self.at(")"):
                if self.next() is self.done:
                    raise Stuck(")")
            words = P("{0}, over the rows {1}", words, code(self.source(start)))
        return words

    def sorted(self):
        words = self.value()
        if self.take("USING"):
            self.next()
        if self.take("DESC"):
            words = P("{0} from high to low", words)
        else:
            self.take("ASC")
        if self.take("NULLS", "FIRST"):
            words = P("{0}, empty ones first", words)
        elif self.take("NULLS", "LAST"):
            words = P("{0}, empty ones last", words)
        return words

    def case(self):
        """CASE … END. A short one stays in the sentence, a long one gets a line for each case."""
        start = self.i
        self.need("CASE")
        of = None if self.at("WHEN") else self.value()
        cases = []
        while self.at("WHEN"):
            at = self.i
            self.i += 1
            kept, self.r.later = self.r.later, []
            test = self.value()
            if of is not None:
                while self.take(","):
                    test = P(BINARY["or"], test, self.value())
                test = binary("==", of, test)
            self.need("THEN")
            cases.append((self.value(), test, at, self.before(), self.r.later))
            self.r.later = kept
        other = None
        if self.at("ELSE"):
            at = self.i
            self.i += 1
            kept, self.r.later = self.r.later, []
            other = self.value(), None, at, self.before(), self.r.later
            self.r.later = kept
        self.need("END")
        lines = self.t[start].line, self.before()
        if len(cases) == 1 or len(cases) < 4 and lines[1] - lines[0] < 2:
            for c in (*cases, *([other] if other else [])):
                self.r.later += c[4]
            words = other[0] if other else P("nothing (null)")
            for value, test, *_ in reversed(cases):
                words = P("{0} if {1}, otherwise {2}", value, test, words)
            return self.group(words)

        def rows(steps):
            with steps.inside():
                for value, test, at, last, apart in (*cases, *([other] if other else [])):
                    self.r.later = list(apart)
                    steps.add("Check" if test else "Else", P("It is {0} if {1}", value, test) if test else P("Otherwise it is {0}", value), (self.t[at].line, last))
            self.r.cover(lines[1], lines[1])

        self.r.apart(lines, rows)
        return P("the value chosen below")

    # Values with a grammar of their own; the word itself has been read.
    def say_null(self):
        return P("nothing (null)")

    def say_true(self):
        return P("true")

    def say_false(self):
        return P("false")

    def say_default(self):
        return P("its usual value")

    def say_exists(self):
        words = self.query_value()
        return P("the query below finds a row") if words.key == "the result of the query below" else P("there is a row in {0}", words)

    def say_not(self):
        return self.opposite(self.value(4))

    def say_prior(self):
        return P("the previous {0}", self.first())

    def say_cast(self):
        self.need("(")
        words = self.value()
        self.need("AS")
        words = self.converted(words, self.type())
        while not self.at(")"):
            self.next() if self.now is not self.done else self.need(")")
        self.need(")")
        return words

    say_try_cast = say_cast

    def say_convert(self):
        self.need("(")
        if self.dialect == "mysql":
            words = self.value()
            if self.take("USING"):
                words = self.converted(words, self.name())
            else:
                self.need(",")
                words = self.converted(words, self.type())
        else:
            kind = self.type()
            self.need(",")
            words = self.converted(self.value(), kind)
            if self.take(","):
                self.value()
        self.need(")")
        return words

    say_try_convert = say_convert

    def say_count(self):
        self.need("(")
        if self.take("*"):
            words = P("the number of rows")
        elif self.take("DISTINCT"):
            words = P("the number of different {0}", listed(self.many(self.value, ")")))
        else:
            words = P("the number of rows with a value for {0}", self.value()) if self.now.kind != "number" else P("the number of rows") if self.next() else None
        self.need(")")
        return self.over(words)

    def say_extract(self):
        self.need("(")
        part = self.next()
        self.need("FROM")
        words = P({"YEAR": "the year of {0}", "MONTH": "the month of {0}", "DAY": "the day of {0}"}[part.up], self.value()) if part.up in ("YEAR", "MONTH", "DAY") else P("the part {0} of {1}", part.text.lower(), self.value())
        self.need(")")
        return words

    def say_position(self):
        self.need("(")
        what = self.value(5)
        self.need("IN")
        words = P("the place of {0} in {1}", what, self.value())
        self.need(")")
        return words

    def say_substring(self):
        self.need("(")
        words = self.value()
        if self.take("FROM"):
            words = P("the part of {0} from place {1}", words, self.value())
            if self.take("FOR"):
                words = P("{0}, {1} characters long", words, self.value())
        else:
            self.need(",")
            words = P("the part of {0} from place {1}", words, self.value())
            if self.take(","):
                words = P("{0}, {1} characters long", words, self.value())
        self.need(")")
        return words

    say_substr = say_substring

    def say_trim(self):
        self.need("(")
        side = self.next().up if self.one("BOTH", "LEADING", "TRAILING") else None
        what = self.value() if not self.at("FROM") else None
        if self.take("FROM"):
            words = P("{0} without {1} around it", self.value(), what) if what else P("{0} without spaces around it", self.value())
        elif side:
            raise Stuck("TRIM")
        else:
            words = P("{0} without spaces around it", what)
        self.need(")")
        return words

    def say_interval(self):
        t = self.now
        words = self.string(self.next()) if t.kind == "string" else self.value(6)
        if self.now.kind == "word" and re.fullmatch(r"(?:YEAR|MONTH|WEEK|DAY|HOUR|MINUTE|SECOND|QUARTER|MICROSECOND)S?(?:_\w+)?", self.now.up):
            unit = self.next().text.lower()
            if self.take("TO"):
                unit += " to " + self.next().text.lower()
            words = f"{words} {unit}"
        self.literal = True
        return P("a span of {0}", words)

    def say_array(self):
        if self.at("("):
            return P("a list of {0}", self.first())
        self.need("[")
        parts = self.many(self.value, "]")
        self.need("]")
        return P("the list {0}", few(parts)) if parts else P("an empty list")

    def say_row(self):
        if not self.at("("):
            return "ROW"
        return P("the group {0}", listed(self.arguments()))

    def say_next(self):
        self.need("VALUE", "FOR")
        return P("the next number of {0}", self.name())

    # ---- Types ----
    def type(self):
        """A type in words: varchar(40) becomes "text of up to 40 characters"."""
        start = self.i
        if self.take("SETOF"):
            return P("rows of {0}", self.type())
        if self.now.kind not in ("word", "name", "var"):
            raise Stuck(self.now.text)
        word = self.plain(self.now).upper() if self.now.kind == "name" else self.now.up
        name = self.name()
        if word in ("DOUBLE", "LONG") and self.one("PRECISION", "RAW"):
            self.i += 1
        if word in ("CHARACTER", "CHAR", "NCHAR", "NATIONAL", "BIT", "BINARY", "LONG"):
            while self.one("VARYING", "CHARACTER", "LARGE", "OBJECT", "VARCHAR"):
                self.i += 1
        if word == "INTERVAL":
            while self.one("YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND", "TO") or self.at("("):
                self.skip() if self.at("(") else self.next()
        if word in ("REF",) and self.take("CURSOR"):
            return P("cursor")
        size = []
        if self.at("(") and word != "TABLE":
            self.i += 1
            while not self.at(")"):
                if self.now is self.done:
                    raise Stuck(")")
                t = self.next()
                if t.up == "," and self.now.kind in ("word", "name") and self.now.line > t.line and self.ahead().kind in ("word", "name"):  # the next column: a bracket is missing
                    self.i -= 1
                    self.r.trouble.append(t.line)
                    raise Stuck(")")
                if t.up != ",":
                    size.append(self.quoted(t) if t.kind == "string" else t.text)
            self.i += 1
        plain = TYPES.get(word) if self.i > start and "." not in name else None
        if word in ("NATIONAL", "LONG"):
            plain = "text"
        words = P(plain) if plain else name
        if word in ("ENUM", "SET") and size:
            words = P("one of {0}" if word == "ENUM" else "any of {0}", few(size, 8))
        elif plain in SIZED and size:
            words = P("{0} of any length", P(plain)) if size[0].upper() == "MAX" else P("{0} of up to {1} characters" if plain != "binary data" else "{0} of up to {1} bytes", P(plain), size[0])
        elif plain == "number" and len(size) > 1 and size[1] != "0":
            words = P("number with up to {0} digits, {1} of them decimals", size[0], size[1])
        elif plain == "number" and size and size[0] != "*":
            words = P("whole number with up to {0} digits", size[0])
        elif size and not plain:
            words = f"{name}({', '.join(size)})"
        if self.one("WITH", "WITHOUT") and (self.ahead().up == "TIME" or self.ahead().up == "LOCAL"):
            zone = self.next().up == "WITH"
            while self.one("LOCAL", "TIME", "ZONE"):
                self.i += 1
            words = P("{0} with time zone", words) if zone else words
        while True:
            if self.one("UNSIGNED", "SIGNED", "ZEROFILL"):
                words = P("{0}, never negative", words) if self.next().up == "UNSIGNED" else words
            elif self.at("CHARACTER", "SET") or self.at("CHARSET"):
                self.i += 1 + self.at("CHARACTER", "SET")
                self.name()
            elif self.at("[") and self.ahead().up == "]" or self.at("[") and self.ahead(2).up == "]":
                self.i += 2 + (self.ahead().up != "]")
                words = P("a list of {0}", words)
            elif self.at("ARRAY") and word != "ARRAY":
                self.i += 1
                words = P("a list of {0}", words)
            elif self.one("BYTE", "CHAR") and self.ahead(-1).up == ")":
                self.i += 1
            else:
                return words

    # ---- Queries ----
    def query_value(self, bracketed=True):
        """A query used as a value: in the sentence when it is short, on lines of its own when it is not."""
        first = self.line()
        kept, self.r.later = self.r.later, []
        if bracketed:
            self.need("(")
        if bracketed and self.at("(") and not self.query_follows():
            raise Stuck("(")
        bits = self.query()
        if bracketed:
            self.need(")")
        last = self.before()
        inner, self.r.later = self.r.later, kept
        if self.short(bits):
            for b in bits:
                self.r.later += b.apart
            words = bits[0].words
            words = words.parts[0] if isinstance(words, Phrase) and words.key == "Look up {0}" else words
            for b in bits[1:]:
                words = P("{0}, {1}", words, self.small(b.words))
            return self.group(words)

        def rows(steps):
            with steps.inside():
                self.show(bits, steps)
            self.r.cover(last, last)

        self.r.apart((first, last), rows)
        self.r.later += inner
        return P("the result of the query below")

    @staticmethod
    def small(words):
        if isinstance(words, Phrase) and not words.key.startswith("{"):
            return type(words)(words.key[0].lower() + words.key[1:], *words.parts)
        return words

    def short(self, bits):
        return len(bits) < 7 and bits[-1].last - bits[0].first < 2 and not any(b.inside or b.apart for b in bits)

    def show(self, bits, steps, last=None):
        """The lines of the explanation for a query."""
        if self.short(bits) and sum(len(b.words) for b in bits) < 260:
            words = bits[0].words
            for b in bits[1:]:
                words = P("{0}, {1}", words, self.small(b.words))
            return steps.add(bits[0].tag, words, (bits[0].first, max(bits[-1].last, last or 0)))
        self.put(bits[0], steps)
        with steps.inside():
            for b in bits[1:]:
                self.put(b, steps)
        if last:
            self.r.cover(last, last)

    def read_from(self, name):
        if name and name.lower() not in self.made and name[:1] not in "@:":
            self.reads.setdefault(name)

    def query(self):
        """A whole query: its parts, in the order of the file."""
        bits = []
        if self.at("WITH"):
            bits += self.lists()
        while True:
            if self.at("("):
                self.i += 1
                bits += self.query()
                self.need(")")
            elif self.at("VALUES"):
                start = self.i
                self.i += 1
                rows = self.many(self.first if self.at("(") else self.value, ";", ")")
                bits.append(self.bit(start, P("Give back {0} written-out rows", len(rows)) if len(rows) > 3 else P("Give back the rows {0}", listed(rows))))
            elif self.at("TABLE"):
                start = self.i
                self.i += 1
                name = self.name()
                self.read_from(name)
                bits.append(self.bit(start, P("Look up {0}", P("every column of {0}", name))))
            else:
                bits += self.select()
            bits += self.ending()
            start = self.i
            if not self.one("UNION", "INTERSECT", "EXCEPT", "MINUS"):
                return bits
            word = self.next().up
            every = self.take("ALL")
            self.take("DISTINCT")
            words = {"UNION": "Add the rows of the next query, without repeats", "INTERSECT": "Keep only rows the next query gives too"}.get(word, "Leave out rows the next query gives")
            bits.append(self.bit(start, P("Add the rows of the next query") if every and word == "UNION" else P(words)))

    def lists(self):
        """WITH name AS (query), …: lists worked out first."""
        bits, start = [], self.i
        self.need("WITH")
        again = self.take("RECURSIVE")
        if self.take("XMLNAMESPACES"):
            at = self.i
            self.skip()
            bits.append(self.bit(start, P("Using the XML names {0}", code(self.source(at)))))
            start = self.i
            if not self.take(","):
                return bits
        while True:
            name = self.name()
            self.made.add(name.lower())
            if self.at("("):
                self.skip()
            self.need("AS")
            self.take("NOT", "MATERIALIZED") or self.take("MATERIALIZED")
            self.need("(")
            kept, self.r.later = self.r.later, []
            inner = self.query() if self.query_follows() else self.changing()
            self.need(")")
            while self.one("SEARCH", "CYCLE"):
                while not self.one("SELECT", ",", "INSERT", "UPDATE", "DELETE"):
                    if self.next() is self.done:
                        raise Stuck("SELECT")
            self.r.later = kept
            bits.append(self.bit(start, P("First work out the list {0}, which may build on itself", name) if again else P("First work out the list {0}", name), inside=inner))
            start = self.i
            if not self.take(","):
                return bits

    def changing(self):
        raise Stuck(self.now.text)

    def into_variables(self):
        return self.dialect != "tsql" and (self.routine or self.now.kind == "var")

    def select(self):
        start = self.i
        self.need("SELECT")
        self.scopes.append(self.short_names())
        extra = []
        while self.one("DISTINCT", "ALL", "SQL_CALC_FOUND_ROWS", "STRAIGHT_JOIN", "UNIQUE", "TOP"):
            word = self.next().up
            if word in ("DISTINCT", "UNIQUE"):
                if self.take("ON"):
                    self.need("(")
                    extra.append(P("only the first row for each {0}", listed(self.many(self.value, ")"))))
                    self.need(")")
                else:
                    extra.append(P("without repeats"))
            elif word == "TOP":
                many = self.smallest()
                percent = self.take("PERCENT")
                self.take("WITH", "TIES")
                extra.append(P("at most {0} percent of the rows", self.bare(many)) if percent else P("at most {0} rows", self.bare(many)))
        head_line = self.before()
        columns, targets = [], []
        while not self.one("FROM", "INTO", ";", ")", "WHERE", "BULK") and self.now is not self.done:
            at = self.i
            kept, self.r.later = self.r.later, []
            words, target = self.column()
            columns.append(self.bit(at, words))
            targets.append(target)
            self.r.later = kept
            if not self.take(","):
                break
        lead = "Look up {0}"
        if columns and all(targets):  # SELECT @a = …: puts values into variables
            lead = "Work out {0}"
        if not columns:
            raise Stuck(self.now.text)
        spread = columns[-1].last > max(columns[0].first, head_line) + 1 and len(columns) > 1
        if spread:
            bits = [Bit(P(lead, P("these values")), self.t[start].line, columns[-1].last, inside=columns)]
        else:
            bits = [Bit(P(lead, few([c.words for c in columns], 12)), self.t[start].line, columns[-1].last, [a for c in columns for a in c.apart])]
        for e in extra:
            bits[0].words = P("{0}, {1}", bits[0].words, e)
        bits += self.into()
        if self.at("FROM"):
            bits += self.sources()
            bits += self.into()
        bits += self.clauses()
        self.scopes.pop()
        return bits

    def into(self):
        start = self.i
        gather = self.take("BULK", "COLLECT")
        if not self.take("INTO"):
            return []
        if self.one("OUTFILE", "DUMPFILE"):
            self.i += 1
            words = P("write the result to the file {0}", self.quoted(self.next()))
            while not self.one("FROM", ";", ")") and self.now is not self.done:
                self.next()
            return [self.bit(start, words)]
        self.take("STRICT")
        if self.into_variables():
            names = listed(self.many(self.name_with_place, "FROM"))
            return [self.bit(start, P("put all of it into {0}", names) if gather else P("put the result into {0}", names))]
        while self.one("TEMP", "TEMPORARY", "UNLOGGED", "TABLE"):
            self.i += 1
        name = self.name()
        self.changes.setdefault(name)
        self.made.add(name.lower())
        return [self.bit(start, P("put the result into the new table {0}", name))]

    def name_with_place(self):
        name = self.name()
        if self.at("("):
            self.i += 1
            name = item(self.value(), name)
            self.need(")")
            if self.take("."):
                name = P("{1} of {0}", name, self.name())
        return name

    def column(self):
        """One value of a query, with the name it gets; and whether it goes into a variable."""
        if self.now.kind == "var" and self.ahead().up in ("=", "+=", "-="):
            name = self.next().text
            op = self.next().up
            value = self.value()
            return P("{0} set to {1}", name, value if op == "=" else binary(op[0], name, value)), True
        if self.dialect == "tsql" and self.now.kind in ("word", "name", "string") and self.ahead().up == "=" and self.now.up not in RESERVED:
            name = self.plain(self.now) if self.now.kind != "string" else self.string(self.now)
            self.i += 2
            return P("{0} as {1}", self.value(), name), False
        words = self.value()
        named = self.take("AS")
        if self.now.kind in ("name", "word", "string") and (named or self.is_name() or self.now.kind == "string"):
            t = self.next()
            name = self.string(t) if t.kind == "string" else self.plain(t)
            words = P("{0} as {1}", words, name)
        return words, False

    # Where the rows come from
    def sources(self):
        start = self.i
        self.need("FROM")
        bits = [self.bit_of(start, lambda: P("From {0}", self.table()))]
        while True:
            start = self.i
            if self.take(","):
                self.take("LATERAL")
                bits.append(self.bit_of(start, lambda: P("Combined with every row of {0}", self.table())))
                continue
            kind = self.join_kind()
            if not kind:
                return bits
            bits.append(self.bit_of(start, lambda: self.join(kind)))

    def bit_of(self, start, words):
        kept, self.r.later = self.r.later, []
        b = self.bit(start, words())
        self.r.later = kept
        return b

    def join_kind(self):
        """The words JOIN, LEFT OUTER JOIN and so on."""
        k, seen = 0, []
        while self.ahead(k).up in ("INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "NATURAL", "HASH", "LOOP", "MERGE", "REMOTE", "ASOF"):
            seen.append(self.ahead(k).up)
            k += 1
        if self.ahead(k).up not in ("JOIN", "APPLY", "STRAIGHT_JOIN"):
            return None
        apply = self.ahead(k).up == "APPLY"
        self.i += k + 1
        self.take("LATERAL")
        if apply:
            return "FOR EACH OUTER" if "OUTER" in seen else "FOR EACH"
        side = next((s for s in seen if s in ("LEFT", "RIGHT", "FULL", "CROSS")), "INNER")
        return "NATURAL " + side if "NATURAL" in seen else side

    def join(self, kind):
        table = self.table()
        if kind in ("FOR EACH", "FOR EACH OUTER"):
            return P("For each row, joined with {0}", table) if kind == "FOR EACH" else P("For each row, joined with {0} if there is any", table)
        test = P("columns of the same name are equal") if kind.startswith("NATURAL") else None
        kind = kind.rsplit(" ", 1)[-1]
        nested = []
        while self.one("JOIN", "INNER", "LEFT", "RIGHT", "FULL", "CROSS") and test is None:  # a JOIN b JOIN c ON … ON …
            more = self.join_kind()
            nested.append(self.join(more))
        for n in nested:
            table = P("{0}, {1}", table, self.small(n))
        if self.take("ON"):
            test = self.value()
        elif self.take("USING"):
            self.need("(")
            test = P("both have the same {0}", listed(self.many(self.name, ")")))
            self.need(")")
            if self.take("AS"):
                self.name()
        if test is None:
            return P("Combined with every row of {0}", table)
        return P({"LEFT": "With the matching rows of {0}, if there are any, where {1}", "RIGHT": "With every row of {0}, even without a match, where {1}", "FULL": "With all rows of {0}, matching or not, where {1}"}.get(kind, "Joined with {0} where {1}"), table, test)

    def table(self):
        """Something rows come from: a table, a query, a function."""
        self.take("ONLY") or self.take("LATERAL")
        if self.at("("):
            if self.query_follows():
                words = self.query_value()
                name = self.alias()
                return P("{0}, called {1}", words, name) if name else words
            self.i += 1
            words = self.table()
            while self.now.up != ")":
                kind = self.join_kind()
                if not kind:
                    if not self.take(","):
                        raise Stuck(self.now.text)
                    words = P("{0}, {1}", words, P("combined with every row of {0}", self.table()))
                    continue
                words = P("{0}, {1}", words, self.small(self.join(kind)))
            self.need(")")
            self.alias()
            return self.group(words)
        if self.at("VALUES"):
            return self.first()
        self.take("::")
        start = self.i
        name = self.name()
        if self.at("("):
            if self.ahead(1).up in ("NOLOCK", "READPAST", "UPDLOCK", "TABLOCK", "HOLDLOCK"):
                hint = self.i
                self.skip()
                words = P("{0} with the setting {1}", name, code(self.source(hint)))
            else:
                words = P("the rows of {0}", self.called(name, start))
            if self.take("WITH", "ORDINALITY"):
                words = P("{0}, numbered", words)
            if self.at("WITH") and self.ahead().up == "(":
                self.i += 1
                self.skip()
        else:
            self.read_from(name)
            words = name
        self.take("*")
        if self.at("PARTITION") and self.ahead().up == "(":
            self.i += 1
            self.skip()
        called = self.alias()
        if self.one("TABLESAMPLE", "SAMPLE"):
            self.i += 1
            sample = self.i
            if self.is_name():
                self.name()
            self.skip()
            words = P("a random part of {0}, {1}", words, code(self.source(sample)))
            called = called or self.alias()
        while self.at("WITH") and self.ahead().up == "(" or self.one("FORCE", "IGNORE", "USE") and self.ahead().up in ("INDEX", "KEY"):
            hint = self.i
            while not self.at("("):
                self.i += 1
            self.skip()
            words = P("{0} with the setting {1}", words, code(self.source(hint)))
        if self.one("PIVOT", "UNPIVOT"):
            hint = self.i
            self.i += 1
            self.skip()
            words = P("{0}, with rows and columns swapped by {1}", words, code(self.source(hint)))
            called = self.alias()
        if called and (called.lower() not in (self.scopes[-1] if self.scopes else {}) or words is not name):
            words = P("{0}, called {1}", words, called) if called.lower() != words.lower() else words
        return words

    def alias(self):
        named = self.take("AS")
        name = None
        if self.now.up in NOT_SHORT and self.now.line > self.before():
            return None
        if self.now.kind in ("word", "name", "string") and (named or self.is_name()) and not (not named and self.now.up in ("PARTITION", "USE", "SAMPLE", "THEN", "KEY", "PRIMARY")):
            name = self.plain(self.next())
        if (name or named) and self.at("("):
            self.skip()
        return name

    def conditions(self, words, start):
        """A condition: one line when it is short, a line for each part when it is long."""
        first = self.i
        parts = []
        at = self.i
        while True:
            parts.append(self.bit_of(at, lambda: self.value(3)))
            at = self.i
            if not self.take("AND"):
                break
        if self.at("OR") or len(parts) == 1 or parts[-1].last - parts[0].first < 2:
            self.i = first
            return self.bit_of(start, lambda: P(words, self.bare(self.value())))
        for p in parts:
            p.words, p.tag = self.bare(p.words), "Check"
        return Bit(P(words, P("all of this is true")), self.t[start].line, parts[-1].last, inside=parts)

    def clauses(self):
        """Everything between the sources and the order."""
        bits = []
        while True:
            start = self.i
            if self.take("WHERE"):
                bits.append(self.conditions("Only rows where {0}", start))
            elif self.at("CONNECT", "BY") or self.at("START", "WITH"):
                begin = self.next().up == "START"
                self.i += 1
                self.take("NOCYCLE")
                bits.append(self.bit_of(start, lambda: P("Starting with rows where {0}" if begin else "Then going on to rows where {0}", self.bare(self.value()))))
            elif self.take("GROUP", "BY"):
                bits.append(self.bit_of(start, lambda: P("One row for each {0}", listed(self.many(self.grouping, ";", ")", "HAVING", "ORDER")))))
                if self.take("WITH", "ROLLUP"):
                    bits[-1].words = P("{0}, with totals", bits[-1].words)
            elif self.take("HAVING"):
                bits.append(self.conditions("Only groups where {0}", start))
            elif self.take("QUALIFY"):
                bits.append(self.conditions("Only rows where {0}", start))
            elif self.take("WINDOW"):
                def named():
                    name = self.name()
                    self.need("AS")
                    self.need("(")
                    words = self.window(P("the window {0}", name))
                    self.need(")")
                    return words
                bits.append(self.bit_of(start, lambda: P("Using {0}", listed(self.many(named, ";", ")")))))
            else:
                return bits

    def grouping(self):
        if self.one("ROLLUP", "CUBE", "GROUPING"):
            start = self.i
            self.i += 1
            self.take("SETS")
            self.skip()
            return P("group and total of {0}", code(self.source(start)))
        return self.value()

    def ending(self):
        """Order, number of rows and locks: what may stand at the very end of a query."""
        bits = []
        while True:
            start = self.i
            if self.take("ORDER", "BY") or self.take("ORDER", "SIBLINGS", "BY"):
                bits.append(self.bit_of(start, lambda: P("Sorted by {0}", listed(self.many(self.sorted, ";", ")", "LIMIT")))))
            elif self.take("LIMIT"):
                def limit():
                    if self.take("ALL"):
                        return P("All rows")
                    many = self.value()
                    if self.take(","):
                        return P("At most {0} rows after the first {1}", self.value(), many)
                    return P("At most {0} rows", many)
                bits.append(self.bit_of(start, limit))
            elif self.take("OFFSET"):
                bits.append(self.bit_of(start, lambda: P("Skipping the first {0} rows", self.value())))
                self.take("ROWS") or self.take("ROW")
            elif self.at("FETCH") and self.ahead().up in ("FIRST", "NEXT") and self.ahead(2).up not in ("FROM",):
                self.i += 2
                bits.append(self.bit_of(start, lambda: P("At most {0} rows", self.value() if not self.one("ROW", "ROWS") else "1")))
                while self.one("ROW", "ROWS", "ONLY", "WITH", "TIES", "PERCENT"):
                    self.i += 1
            elif self.at("FOR") and self.ahead().up in ("UPDATE", "SHARE", "NO", "KEY", "XML", "JSON", "BROWSE", "SYSTEM_TIME"):
                kind = self.ahead().up
                self.i += 1
                if kind in ("XML", "JSON"):
                    while not self.one(";", ")") and self.now is not self.done and self.now.kind != "go" and (self.now.kind == "word" and self.now.up not in RESERVED or self.now.kind != "word"):
                        self.skip() if self.at("(") else self.next()
                    bits.append(self.bit(start, P("Given back as one {0} text", kind)))
                    continue
                while self.one("UPDATE", "SHARE", "NO", "KEY", "OF", "NOWAIT", "SKIP", "LOCKED", "WAIT"):
                    if self.next().up == "OF":
                        self.many(self.name)
                bits.append(self.bit(start, P("Nobody else may change these rows until this is finished")))
            elif self.at("LOCK", "IN"):
                self.i += 4
                bits.append(self.bit(start, P("Nobody else may change these rows until this is finished")))
            elif self.at("WITH") and self.ahead().up in ("UR", "CS", "RS", "RR", "NO", "CHECK", "READ"):
                self.i += 1
                while self.now.kind == "word" and self.now.up not in RESERVED:
                    self.i += 1
                bits.append(self.bit(start, P("With the setting {0}", code(self.source(start)))))
            elif self.at("OPTION") and self.ahead().up == "(":
                self.i += 1
                self.skip()
                bits.append(self.bit(start, P("With the setting {0}", code(self.source(start)))))
            elif not (bits or self.routine) or not (more := self.into()):
                return bits
            else:
                bits += more


COMPOUND = {*(w for w in BINARY.values()), "{0} joined with {1}", "{0} overlaps {1}", *(k for k in OPPOSITE if k.startswith("{0}")), "minus {0}"}
