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
"""SQL: what each query, table and procedure reads, changes and gives back. Queries and tables are shown as sections;
procedures, functions and triggers as step-by-step functions."""
import re
from analyze_code import Steps
from phrases import OPPOSITE, P, Phrase, assign, call, code, few, listed, one_line, q, set_to
from rules.sql_values import Bit, HINTS, RESERVED, Stuck, Token, Values, dialect_of, tokens

# Words a statement begins with, for files that leave out the semicolons.
BEGINNINGS = set("""SELECT INSERT UPDATE DELETE MERGE WITH CREATE ALTER DROP TRUNCATE SET DECLARE IF WHILE BEGIN END RETURN PRINT EXEC EXECUTE USE GRANT REVOKE COMMIT ROLLBACK RAISERROR THROW FETCH OPEN CLOSE DEALLOCATE
ELSE ELSIF ELSEIF SAVE GOTO BREAK CONTINUE WAITFOR DBCC CALL REPLACE COMMENT ANALYZE VACUUM EXPLAIN SHOW BACKUP RESTORE KILL CHECKPOINT DENY RECONFIGURE""".split())
KINDS = {"TABLE": "table", "VIEW": "view", "MATERIALIZED VIEW": "stored view", "INDEX": "index", "SEQUENCE": "counter", "SCHEMA": "schema", "DATABASE": "database", "FUNCTION": "function", "PROCEDURE": "procedure", "PROC": "procedure", "TRIGGER": "trigger",
         "TYPE": "type", "DOMAIN": "type", "EXTENSION": "extension", "USER": "user", "ROLE": "role", "LOGIN": "login", "POLICY": "access rule", "PACKAGE": "package", "PACKAGE BODY": "package", "SYNONYM": "second name", "EVENT": "timed job", "COLUMN": "column",
         "CONSTRAINT": "rule", "RULE": "rule", "AGGREGATE": "function", "TABLESPACE": "storage area", "TYPE BODY": "type", "STATISTICS": "statistics", "LANGUAGE": "language", "SERVER": "server", "FOREIGN TABLE": "table in another database", "OPERATOR": "operator",
         "CAST": "conversion", "COLLATION": "sorting rule", "PUBLICATION": "publication", "SUBSCRIPTION": "subscription", "DIRECTORY": "folder", "DATABASE LINK": "connection to another database", "CONTEXT": "context", "MASTER KEY": "key", "CERTIFICATE": "certificate",
         "DIMENSION": "dimension", "VIRTUAL TABLE": "search table", "LARGE OBJECT": "large object", "TEXT SEARCH CONFIGURATION": "text search setting", "TEXT SEARCH DICTIONARY": "text search setting", "EVENT TRIGGER": "trigger", "PROFILE": "profile", "PUBLIC SYNONYM": "second name",
         "ASSEMBLY": "program library", "SESSION": "session", "SYSTEM": "database system", "PARTITION FUNCTION": "splitting rule", "PARTITION SCHEME": "splitting rule", "EVENT SESSION": "recording of events", "RESOURCE GROUP": "resource group", "WORKLOAD GROUP": "resource group", "GROUP": "group", "TRANSFORM": "conversion", "ACCESS METHOD": "access method"}
RISES = {"Raise {0}"}


class Sql(Values):
    def __init__(self, reading, dialect, list_of_tokens):
        super().__init__(reading, dialect, list_of_tokens)
        self.names = {}  # functions defined in this file, by their name in small letters
        self.name_of_routine = None
        self.variables = set()

    # ---- One statement ----
    def ended(self):
        return self.now is self.done or self.now.kind in ("go", "order") or self.now.up == ";"

    def statement(self, steps):
        """One statement with its semicolon. What the reader does not know is shown as not explained."""
        start, rows = self.i, len(steps.rows)
        scopes, self.scopes = self.scopes, list(self.scopes)
        self.r.later = []
        try:
            self.known(steps)
            fine = self.ended() or self.i > start and self.ahead(-1).up == ";" or self.new_line() and (self.dialect in ("tsql", "any") or self.now.up in ("END", "ELSE", "ELSIF", "ELSEIF", "WHEN", "EXCEPTION", "UNTIL")) or self.one("END", "ELSE", "UNTIL", "ELSIF", "ELSEIF", "EXCEPTION") or self.dialect == "tsql" and self.now.up in BEGINNINGS
            if not fine:
                self.leftover(self.i, steps)
        except (Stuck, IndexError, AttributeError, KeyError, TypeError) as e:
            if not isinstance(e, Stuck):
                self.r.faults.append(f"line {self.t[start].line}, sql: {type(e).__name__}: {e}")
            self.r.later = []
            if self.i <= start or len(steps.rows) == rows:
                self.i = start
            self.leftover(self.i, steps)
        self.scopes = scopes
        if self.at(";"):
            self.r.cover(self.line(), self.line())
            self.i += 1
        elif self.i == start:
            self.i += 1

    def new_line(self):
        named = self.dialect == "tsql" and self.now.kind == "word" and self.ahead().up == ":" and self.now.up not in RESERVED  # a place to jump to
        return (self.now.up in BEGINNINGS or named) and not (self.now.up == "REPLACE" and self.ahead().up == "(") and (not self.i or self.t[self.i - 1].last < self.now.line)

    def leftover(self, start, steps):
        """Everything up to the end of the statement was not understood."""
        self.i, depth = start, 0
        while self.now is not self.done:
            t = self.now
            if depth <= 0 and (self.ended() or self.i > start and self.new_line() and self.dialect in ("tsql", "any")):
                break
            depth += (t.up == "(") - (t.up == ")")
            self.i += 1
        if self.i > start:
            self.unknown(start, steps)

    def unknown(self, start, steps):
        first, last = self.t[start].line, self.before()
        steps.rows.append(dict(line=first, end=last, tag="Review", body=self.r.keep(P("Not explained: {0}", code(self.source(start), 120))), depth=steps.depth, when=steps.when))
        self.r.doubt()
        self.r.cover(first, last)

    def unclosed(self, steps, sign, n=None):
        """The statement ends before a bracket is closed."""
        n = n or self.before()
        steps.rows.append(dict(line=n, end=n, tag="Review", body=self.r.keep(P("Not explained: a closing {0} is missing here, so what follows may not work as written", q(sign))), depth=steps.depth, when=steps.when))
        self.r.trouble.append(n)
        self.r.doubt()
        self.r.cover(n, n)

    def known(self, steps):
        t, start = self.now, self.i
        if t.kind in ("data", "broken"):
            raise Stuck(t.text)
        if t.up == "<<" or t.kind == "word" and self.ahead().up == ":" and t.up not in RESERVED:
            return self.label(steps)
        method = getattr(self, "do_" + t.up.lower(), None) if t.kind == "word" else None
        if t.up in ("SELECT", "WITH", "VALUES", "(", "TABLE"):
            return self.do_query(steps)
        if method and self.ahead().up not in (":=", ".") and not (self.ahead().up == "=" and t.up not in ("SET",)):
            return method(steps)
        if t.kind in ("word", "name", "var"):
            return self.other(steps)
        raise Stuck(t.text)

    def say(self, start, words, steps, tag="Action"):
        self.put(self.bit(start, words, tag), steps)

    def close(self, *words):
        """The words that end a block; they belong to it."""
        first = self.line()
        self.need(*words)
        self.r.cover(first, self.before())

    # ---- Queries and changes ----
    def do_query(self, steps):
        start = self.i
        if self.at("WITH"):
            lists = self.lists()
            if self.one("INSERT", "UPDATE", "DELETE", "MERGE"):
                for b in lists:
                    self.put(b, steps)
                return self.known(steps)
            self.i = start
        bits = self.query()
        self.show(bits, steps, self.before())

    def changing(self):
        """INSERT, UPDATE or DELETE inside a list worked out first."""
        kept = Steps(self.r, "")
        start = self.i
        words = {"INSERT": self.insert, "UPDATE": self.update, "DELETE": self.delete}.get(self.now.up)
        if not words:
            raise Stuck(self.now.text)
        del kept, start
        return words()

    def do_insert(self, steps):
        bits = self.insert()
        self.show(bits, steps, self.before())

    do_replace = do_insert

    def target(self):
        name = self.name()
        self.changes.setdefault(self.resolve(name))
        return name

    def insert(self):
        start = self.i
        over = self.next().up == "REPLACE"
        while self.one("INTO", "IGNORE", "LOW_PRIORITY", "DELAYED", "OR", "REPLACE", "ABORT", "FAIL", "TOP", "ALL"):
            over |= self.next().up == "REPLACE"
        table = self.target()
        self.scopes.append({})
        while self.at("WITH") and self.ahead().up == "(":
            self.i += 1
            self.skip()
        self.take("AS") and self.name()
        columns = []
        if self.at("(") and not self.query_follows():
            self.i += 1
            columns = self.many(self.name, ")")
            self.need(")")
        if self.at("OVERRIDING"):
            self.i += 3
        extra = self.output()
        if self.take("DEFAULT", "VALUES"):
            bits = [self.bit(start, P("Add a row to {0} with its usual values", table))]
        elif self.one("VALUES", "VALUE") and (self.ahead().up == "(" or self.ahead().kind == "var"):
            self.i += 1
            rows = []
            while True:
                at = self.i
                if self.at("ROW"):
                    self.i += 1
                if self.at("("):
                    self.i += 1
                    rows.append((at, self.many(self.value, ")")))
                    self.need(")")
                else:
                    rows.append((at, [self.value()]))
                if not self.take(","):
                    break
            if len(rows) == 1:
                values = rows[0][1]
                filled = [set_to(c, v) for c, v in zip(columns, values)] if len(columns) == len(values) else values
                words = P("Add a row to {0} with {1}", table, few(filled, 12))
            else:
                words = P("Add {0} rows to {1}, filling {2}", len(rows), table, listed(columns)) if columns else P("Add {0} rows to {1}", len(rows), table)
            bits = [self.bit(start, P("{0}, in place of a row with the same key", words) if over else words)]
        elif self.at("SET"):
            self.i += 1
            bits = [self.bit(start, P("Add a row to {0} with {1}", table, few(self.many(self.setting), 12)))]
        elif self.one("EXEC", "EXECUTE"):
            bits = [self.bit(start, P("Add to {0} the rows the next procedure gives back", table)), self.run()]
        else:
            words = P("Add rows to {0}, filling {1}", table, listed(columns)) if columns else P("Add rows to {0}", table)
            bits = [self.bit(start, P("{0}, in place of rows with the same key", words) if over else words)]
            bits += self.query()
        bits += extra
        start = self.i
        if self.take("ON", "CONFLICT"):
            where = None
            if self.at("("):
                self.i += 1
                where = listed(self.many(self.value, ")"))
                self.need(")")
            elif self.take("ON", "CONSTRAINT"):
                where = self.name()
            if self.take("WHERE"):
                self.value()
            self.need("DO")
            if self.take("NOTHING"):
                bits.append(self.bit(start, P("If the row is already there, do nothing")))
            else:
                self.need("UPDATE", "SET")
                bits.append(self.bit_of(start, lambda: P("If there already is a row with the same {0}, change it: {1}", where or P("key"), few(self.many(self.setting), 12))))
                bits += self.clauses()
        elif self.take("ON", "DUPLICATE", "KEY", "UPDATE"):
            bits.append(self.bit_of(start, lambda: P("If there already is a row with the same {0}, change it: {1}", P("key"), few(self.many(self.setting), 12))))
        elif self.at("AS") and self.is_name(self.ahead()):
            self.i += 2
        bits += self.output()
        self.scopes.pop()
        return bits

    def setting(self):
        """column = value, in SET."""
        if self.at("("):
            self.i += 1
            names = listed(self.many(self.name, ")"))
            self.need(")")
            self.need("=")
            self.take("ROW")
            return set_to(names, self.value())
        name = self.resolve(self.name_with_place())
        op = self.next().up
        if op not in ("=", ":=", "+=", "-=", "*=", "/=", "%=", "."):
            raise Stuck(op)
        if self.now.kind == "var" and self.ahead().up == "=":  # @a = column = value
            other = self.next().text
            self.i += 1
            name = P("{0} and {1}", name, other)
        value = self.value()
        return set_to(name, value) if op in ("=", ":=") else assign(op[0], name, value)

    def output(self):
        """The changed rows given back: RETURNING, or OUTPUT in SQL Server."""
        start = self.i
        if not (self.take("RETURNING") or self.take("OUTPUT")):
            return []
        columns = []
        while True:
            columns.append(self.bit_of(self.i, lambda: self.column()[0]))
            if not self.take(","):
                break
        bits = [Bit(P("Give back {0}", few([c.words for c in columns], 12)), self.t[start].line, self.before(), [a for c in columns for a in c.apart])]
        self.take("BULK", "COLLECT")
        if self.at("INTO"):
            into = self.i
            self.i += 1
            names = listed(self.many(self.name))
            if self.at("("):
                self.skip()
            bits.append(self.bit(into, P("put the result into {0}", names)))
        return bits

    def do_update(self, steps):
        self.show(self.update(), steps, self.before())

    def top(self):
        if self.take("TOP"):
            many = self.bare(self.smallest())
            self.take("PERCENT")
            return P("at most {0} rows", many)
        return None

    def update(self):
        start = self.i
        self.scopes.append(self.short_names())
        self.need("UPDATE")
        most = self.top()
        while self.one("LOW_PRIORITY", "IGNORE", "ONLY", "OR"):
            self.i += 1 + self.at("OR")
        if self.take("STATISTICS"):
            name = self.name()
            while not self.ended() and (self.now.up not in BEGINNINGS or self.at("WITH")):
                self.next()
            self.scopes.pop()
            return [self.bit(start, P("Count the rows of {0} anew, so that queries stay fast", name))]
        name = self.name()
        table = self.scopes[-1].get(name.lower(), name)
        self.changes.setdefault(table)
        bits = [None]
        while self.at("WITH") and self.ahead().up == "(":
            self.i += 1
            self.skip()
        self.alias() if not self.at("SET") else None
        head = self.i
        joins = []
        while self.at(",") or self.join_ahead():
            at = self.i
            if self.take(","):
                joins.append(self.bit_of(at, lambda: P("Combined with every row of {0}", self.table())))
            else:
                kind = self.join_kind()
                joins.append(self.bit_of(at, lambda: self.join(kind)))
        self.i = self.i if joins else head
        words = P("Change rows of {0}", table)
        bits[0] = Bit(P("{0}, {1}", words, most) if most else words, self.t[start].line, self.t[max(start, head - 1)].last)
        bits += joins
        self.need("SET")
        while True:
            at = self.i
            b = self.bit_of(at, self.setting)
            if isinstance(b.words, Phrase) and b.words.key == "{0} set to {1}":
                b.words = P("Set {0} to {1}", *b.words.parts)
            bits.append(b)
            if not self.take(","):
                break
        if len(bits) == 2 + len(joins):
            bits[-1].first = min(bits[-1].first, bits[-1].last)
        self.r.cover(self.t[head].line, self.t[head].line)
        bits += self.output()
        if self.at("FROM"):
            bits += self.sources()
        every = not self.at("WHERE")
        if self.at("WHERE", "CURRENT", "OF"):
            at = self.i
            self.i += 3
            bits.append(self.bit(at, P("Only the row that {0} stands on", self.name())))
        else:
            bits += self.clauses()
        bits += self.ending() + self.output()
        if every:
            bits[0].words = P("{0}, every one of them", bits[0].words)
        self.scopes.pop()
        return bits

    def join_ahead(self):
        kept = self.i
        found = self.join_kind()
        self.i = kept
        return found

    def do_delete(self, steps):
        self.show(self.delete(), steps, self.before())

    def delete(self):
        start = self.i
        self.scopes.append(self.short_names())
        self.need("DELETE")
        most = self.top()
        while self.one("LOW_PRIORITY", "QUICK", "IGNORE"):
            self.i += 1
        again = self.take("FROM")
        self.take("ONLY")
        name = self.name()
        self.take(".", "*")
        table = self.scopes[-1].get(name.lower(), name)
        self.changes.setdefault(table)
        while self.at("WITH") and self.ahead().up == "(":
            self.i += 1
            self.skip()
        if not self.one("FROM", "WHERE", "USING", "OUTPUT", "RETURNING") and not self.ended():
            self.alias()
        bits = [self.bit(start, P("Delete rows of {0}", table))]
        bits += self.output()
        if self.take("USING"):
            self.i -= 1
            self.t[self.i], kept = Token("word", "FROM", self.line(), self.now.start), self.now
            try:
                bits += self.sources()
            finally:
                self.t[self.t.index(next(t for t in self.t[start:] if t.start == kept.start))] = kept
        elif self.at("FROM") and (again or True):
            bits += self.sources()
        if self.at("WHERE", "CURRENT", "OF"):
            at = self.i
            self.i += 3
            bits.append(self.bit(at, P("Only the row that {0} stands on", self.name())))
        elif len(bits) == 1 and not self.at("WHERE") and not self.one("ORDER", "LIMIT"):
            bits[0].words = P("Delete every row of {0}", table)
        bits += self.clauses() + self.ending() + self.output()
        if most:
            bits[0].words = P("{0}, {1}", bits[0].words, most)
        self.scopes.pop()
        return bits

    def do_merge(self, steps):
        start = self.i
        self.need("MERGE")
        self.top()
        self.take("INTO")
        table = self.target()
        while self.at("WITH") and self.ahead().up == "(":
            self.i += 1
            self.skip()
        called = self.alias()
        self.scopes.append({called.lower(): table} if called else {})
        self.put(self.bit(start, P("Bring {0} in line with other rows", table)), steps)
        with steps.inside():
            at = self.i
            self.need("USING")
            self.put(self.bit_of(at, lambda: P("Compared with {0}", self.table())), steps)
            at = self.i
            self.need("ON")
            self.put(self.conditions("Two rows belong together where {0}", at), steps)
            while self.at("WHEN"):
                at = self.i
                self.i += 1
                turned = self.take("NOT")
                self.need("MATCHED")
                source = self.take("BY", "SOURCE")
                self.take("BY", "TARGET")
                words = P("For rows only {0} has", table) if source else P("For rows {0} does not have yet", table) if turned else P("For rows both have")
                if self.take("AND"):
                    words = P("{0}, if {1}", words, self.bare(self.value()))
                self.need("THEN")
                self.put(self.bit(at, words, "Check"), steps)
                with steps.inside(words):
                    at = self.i
                    if self.take("UPDATE", "SET"):
                        for b in self.settings():
                            self.put(b, steps)
                        self.r.cover(self.t[at].line, self.t[at].line)
                        if self.at("WHERE") or self.at("DELETE"):
                            for b in self.clauses():
                                self.put(b, steps)
                    elif self.take("DELETE"):
                        self.say(at, P("Delete the row"), steps)
                    elif self.take("DO", "NOTHING"):
                        self.say(at, P("Do nothing here"), steps)
                    else:
                        self.need("INSERT")
                        columns = []
                        if self.at("("):
                            self.i += 1
                            columns = self.many(self.name, ")")
                            self.need(")")
                        self.need("VALUES")
                        self.need("(")
                        values = self.many(self.value, ")")
                        self.need(")")
                        filled = [set_to(c, v) for c, v in zip(columns, values)] if len(columns) == len(values) else values
                        self.say(at, P("Add a row to {0} with {1}", table, few(filled, 12)), steps)
            for b in self.output() + self.ending():
                self.put(b, steps)
        self.scopes.pop()

    def settings(self):
        """SET a = 1, b = 2: a line for each."""
        found = []
        while True:
            b = self.bit_of(self.i, self.setting)
            if isinstance(b.words, Phrase) and b.words.key == "{0} set to {1}":
                b.words = P("Set {0} to {1}", *b.words.parts)
            found.append(b)
            if not self.take(","):
                return found

    def do_truncate(self, steps):
        start = self.i
        self.i += 1
        self.take("TABLE")
        self.take("ONLY")
        names = self.many(self.target)
        while self.now.kind == "word" and not self.new_line() and not self.ended():
            self.i += 1
        self.say(start, P("Delete every row of {0}", listed(names)), steps)

    # ---- Steps of a procedure ----
    def block(self, steps, *stops):
        while self.now is not self.done and not self.one(*stops):
            if self.at(";"):
                self.i += 1
                continue
            if self.now.kind in ("go", "order"):
                return
            self.statement(steps)

    def label(self, steps):
        start = self.i
        if self.take("<<"):
            name = self.next().text
            self.need(">>")
        else:
            name = self.next().text
            self.need(":")
        self.r.cover(self.t[start].line, self.before())
        if self.one("LOOP", "WHILE", "REPEAT", "BEGIN", "FOR", "FOREACH", "DECLARE"):
            self.loop_name = name
            return self.known(steps)
        self.put(self.bit(start, P("The place called {0}", name), "Prepare"), steps)

    loop_name = None

    def do_begin(self, steps):
        start = self.i
        self.i += 1
        if self.ended() and self.dialect != "tsql" or self.one("TRAN", "TRANSACTION", "WORK", "ISOLATION", "READ", "IMMEDIATE", "EXCLUSIVE", "DEFERRED") or self.one("DISTRIBUTED"):
            while not self.ended() and not self.new_line() and self.now.last == self.t[start].line:
                self.i += 1
            return self.say(start, P("Start a transaction: from here on, all changes count together or not at all"), steps)
        self.r.cover(self.t[start].line, self.t[start].line)
        if self.take("TRY"):
            return self.attempt(start, steps)
        self.take("NOT", "ATOMIC") or self.take("ATOMIC")
        guarded = self.handled(self.i)
        if guarded:
            self.put(self.bit(start, P("Try the following steps"), "Try"), steps)
            with steps.inside():
                self.block(steps, "END", "EXCEPTION")
        else:
            self.block(steps, "END", "EXCEPTION")
        if self.at("EXCEPTION"):
            self.exceptions(steps)
        self.finish()

    def handled(self, i):
        """Whether the block whose steps start here has a part for errors."""
        if self.guards is None:  # one look at all blocks, from the outside in
            self.guards, around = set(), []
            for k, t in enumerate(self.t):
                up, before, after = t.up, self.t[k - 1].up if k else "", self.t[k + 1].up if k + 1 < len(self.t) else ""
                if up in ("BEGIN", "CASE") or up in ("IF", "LOOP") and self.dialect not in ("tsql", "mysql", "any"):
                    if before != "END" and not (up == "IF" and after in ("EXISTS", "NOT") and before in ("TABLE", "VIEW", "FUNCTION", "INDEX", "PROCEDURE", "TRIGGER", "SCHEMA", "SEQUENCE", "TYPE", "ROLE")):
                        around.append(k)
                elif up == "END":
                    around and around.pop()
                elif up == "EXCEPTION" and after == "WHEN" and around:
                    self.guards.add(around[-1])
        while i and self.t[i - 1].up != "BEGIN":
            i -= 1
        return i - 1 in self.guards

    def finish(self, *words):
        """END, END IF, END LOOP name …"""
        first = self.line()
        self.need("END")
        for w in words:
            self.take(w)
        if self.is_name() and self.now.last == self.t[self.i - 1].last and not self.new_line() and self.now.up not in ("CATCH", "TRY"):
            self.i += 1
            while self.at(".") and self.is_name(self.ahead()):
                self.i += 2
        self.r.cover(first, self.before())

    def attempt(self, start, steps):
        self.put(self.bit(start, P("Try the following steps"), "Try"), steps)
        with steps.inside():
            self.block(steps, "END")
        self.close("END", "TRY")
        self.take(";")
        at = self.i
        self.need("BEGIN", "CATCH")
        words = P("If one of the steps above fails")
        self.put(self.bit(at, words, "Catch"), steps)
        with steps.inside(words):
            self.block(steps, "END")
        self.close("END", "CATCH")

    def exceptions(self, steps):
        self.r.cover(self.line(), self.line())
        self.need("EXCEPTION")
        while self.at("WHEN"):
            at = self.i
            self.i += 1
            kinds = []
            while True:
                kinds.append(self.next().text)
                if kinds[-1].upper() == "SQLSTATE":
                    kinds[-1] += " " + self.next().text
                while self.take("."):
                    kinds[-1] += "." + self.next().text
                if not self.take("OR"):
                    break
            self.need("THEN")
            words = P("If one of the steps above fails") if kinds == ["OTHERS"] or kinds == ["others"] else P("If the steps above fail with {0}", self.or_list(kinds))
            self.put(self.bit(at, words, "Catch"), steps)
            with steps.inside(words):
                self.block(steps, "WHEN", "END")

    @staticmethod
    def or_list(words):
        text = words[0]
        for w in words[1:]:
            text = P("{0} or {1}", text, w)
        return text

    def one_or_block(self, steps):
        """In SQL Server a block or the single statement that stands in its place."""
        while self.at(";"):
            self.i += 1
        if self.at("BEGIN") and self.ahead().up not in ("TRAN", "TRANSACTION", "TRY"):
            self.r.cover(self.line(), self.line())
            self.i += 1
            before = len(steps.rows)
            self.block(steps, "END")
            if len(steps.rows) == before:
                self.put(Bit(P("Do nothing here"), self.line(), self.line(), tag="Prepare"), steps)
            self.close("END")
            self.take(";")
        else:
            self.statement(steps)

    def do_if(self, steps):
        start = self.i
        first = True
        while True:
            at = self.i
            self.i += 1
            test = self.bare(self.value())
            words = P("If {0}", test) if first else P("Otherwise, if {0}", test)
            styled = self.take("THEN")
            b = self.bit(at, words, "Check" if first else "Else")
            self.r.later = b.apart
            steps.add(b.tag, words, (b.first, b.last), test=not first)
            with steps.inside(words):
                before = len(steps.rows)
                self.block(steps, "ELSE", "ELSIF", "ELSEIF", "END") if styled else self.one_or_block(steps)
                if len(steps.rows) == before:
                    self.put(Bit(P("Do nothing here"), b.last, b.last, tag="Prepare"), steps)
            if styled and self.one("ELSIF", "ELSEIF"):
                first = False
                continue
            if not styled and self.at("ELSE", "IF"):
                self.i += 1
                first = False
                continue
            break
        if self.at("ELSE"):
            at = self.i
            self.i += 1
            self.put(self.bit(at, P("Otherwise"), "Else"), steps)
            with steps.inside(P("Otherwise")):
                self.block(steps, "END") if styled else self.one_or_block(steps)
        if styled:
            self.close("END", "IF")
        del start

    def repeat(self, start, words, steps, *end):
        """A loop: its line, its steps and its end."""
        b = self.bit(start, words, "Loop")
        self.put(b, steps)
        with steps.inside(words):
            self.block(steps, "END", "UNTIL") if end else self.one_or_block(steps)
        if end:
            self.finish(*end)

    def do_while(self, steps):
        start = self.i
        self.i += 1
        words = P("Repeat while {0}", self.bare(self.value()))
        styled = self.take("LOOP") or self.take("DO")
        self.repeat(start, words, steps, *(("LOOP", "WHILE") if styled else ()))

    def do_loop(self, steps):
        start = self.i
        self.i += 1
        self.repeat(start, P("Repeat until something stops it"), steps, "LOOP")

    def do_repeat(self, steps):
        start = self.i
        self.i += 1
        words = P("Do the following, then repeat until the test at the end holds")
        self.put(self.bit(start, words, "Loop"), steps)
        with steps.inside(words):
            self.block(steps, "UNTIL")
            at = self.i
            self.need("UNTIL")
            self.put(self.bit_of(at, lambda: P("Stop repeating when {0}", self.bare(self.value()))), steps)
        self.finish("REPEAT")

    def do_for(self, steps):
        start = self.i
        self.i += 1
        name = listed(self.many(self.name, "IN"))
        self.need("IN")
        backwards = self.take("REVERSE")
        if self.query_follows():
            bracketed = self.at("(")
            self.i += bracketed
            head = self.t[start].line
            bits = self.query()
            if bracketed:
                self.need(")")
            if self.short(bits):
                of = bits[0].words
                of = of.parts[0] if of.key == "Look up {0}" else of
                for b in bits[1:]:
                    of = P("{0}, {1}", of, self.small(b.words))
                words = P("For each row {0} of {1}", name, P("({0})", of))
                bits = []
            else:
                words = P("For each row {0} of the query below", name)
            self.need("LOOP")
            steps.add("Loop", words, (head, self.before()), (bits[0].first,) * 2 if bits else None)
            with steps.inside(words):
                if bits:
                    self.show(bits, steps)
                    self.r.cover(self.before(), self.before())
                self.block(steps, "END")
            return self.finish("LOOP")
        if self.one("EXECUTE"):
            self.i += 1
            words = P("For each row {0} of {1}", name, P("the query in {0}", self.value()))
            self.using()
        else:
            low = self.value()
            if self.take(".."):
                words = P("For each {0} from {1} down to {2}" if backwards else "For each {0} from {1} to {2}", name, low, self.value())
                if self.take("BY"):
                    words = P("{0}, in steps of {1}", words, self.value())
            else:
                words = P("For each row {0} of {1}", name, low)
        self.need("LOOP")
        self.repeat(start, words, steps, "LOOP")

    def do_foreach(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        if self.take("SLICE"):
            self.next()
        self.need("IN", "ARRAY")
        words = P("For each {0} in {1}", name, self.value())
        self.need("LOOP")
        self.repeat(start, words, steps, "LOOP")

    def do_forall(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        self.need("IN")
        low = self.value()
        if self.take(".."):
            words = P("For each {0} from {1} to {2}", name, low, self.value())
        else:
            words = P("For each {0} in {1}", name, low)
        if self.take("SAVE"):
            self.next()
        self.put(self.bit(start, words, "Loop"), steps)
        with steps.inside(words):
            self.known(steps)

    def leave(self, steps, label, plain, only):
        start = self.i
        self.i += 1
        self.take("LOOP")
        words = P(label, self.next().text) if self.is_name() and not self.new_line() else P(plain)
        if self.take("WHEN"):
            words = P("{0}, but only if {1}", words, self.bare(self.value()))
        self.say(start, words, steps, "Exit")
        del only

    def do_exit(self, steps):
        self.leave(steps, "Leave the {0} loop", "Leave the loop", None)

    do_break = do_exit

    def do_leave(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        self.say(start, P("Leave the {0} loop", name) if name != self.block_name else P("Leave this function"), steps, "Exit")

    block_name = None

    def do_continue(self, steps):
        self.leave(steps, "Skip to the next round of the {0} loop", "Skip to the next loop round", None)

    do_iterate = do_continue

    def do_case(self, steps):
        start = self.i
        self.i += 1
        of = None if self.at("WHEN") else self.value()
        words = P("Choose a case using {0}", of) if of is not None else P("Choose the first case that holds")
        self.put(self.bit(start, words, "Branch"), steps)
        with steps.inside():
            while self.at("WHEN"):
                at = self.i
                self.i += 1
                tests = self.or_list(self.many(self.value, "THEN"))
                self.need("THEN")
                words = P("Case {0}", tests) if of is not None else P("If {0}", tests)
                self.put(self.bit(at, words, "Case" if of is not None else "Check"), steps)
                with steps.inside(words):
                    self.block(steps, "WHEN", "ELSE", "END")
            if self.at("ELSE"):
                at = self.i
                self.i += 1
                words = P("If no case matches")
                self.put(self.bit(at, words, "Else"), steps)
                with steps.inside(words):
                    self.block(steps, "END")
        self.finish("CASE")

    def do_null(self, steps):
        self.i += 1
        self.say(self.i - 1, P("Do nothing here"), steps, "Prepare")

    def do_return(self, steps):
        start = self.i
        self.i += 1
        if self.take("QUERY"):
            if self.take("EXECUTE"):
                words = P("Give back the rows of {0}", P("the query in {0}", self.value()))
                self.using()
                return self.say(start, words, steps, "Return")
            bits = self.query()
            self.put(Bit(P("Give back the rows of this query"), self.t[start].line, self.t[start].line, tag="Return"), steps)
            with steps.inside():
                return self.show(bits, steps, self.before())
        if self.take("NEXT"):
            words = P("Give back {0} as the next row", self.value()) if not self.ended() else P("Give back the next row")
            return self.say(start, words, steps, "Return")
        if self.ended() or self.one("END", "ELSE") or self.new_line():
            return self.say(start, P("Leave this function"), steps, "Exit")
        if self.query_follows() or self.at("(") and self.query_follows(1):
            kept = self.i
            bracketed = self.at("(")
            self.i += bracketed
            bits = self.query()
            if bracketed and not self.take(")"):
                self.i = kept
            else:
                self.put(Bit(P("Give back the rows of this query"), self.t[start].line, self.t[start].line, tag="Return"), steps)
                with steps.inside():
                    return self.show(bits, steps, self.before())
        self.say(start, P("Return {0}", self.bare(self.value())), steps, "Return")

    def do_print(self, steps):
        start = self.i
        self.i += 1
        self.say(start, P("Print {0}", self.bare(self.value())), steps)

    def message(self, text, args):
        """A message with places for values: 'Row % is missing'."""
        return P("the message {0} with {1}", text, listed(args)) if args else P("the message {0}", text)

    def do_raise(self, steps):
        start = self.i
        self.i += 1
        level = self.next().up if self.one("DEBUG", "LOG", "INFO", "NOTICE", "WARNING", "EXCEPTION") else None
        if self.ended():
            return self.say(start, P("Raise the same error again"), steps, "Exit")
        if self.now.kind == "string":
            text = self.quoted(self.next())
            args = []
            while self.take(","):
                args.append(self.value())
            what = self.message(text, args)
        elif self.at("USING"):
            what = P("an error")
        else:
            what = self.name() if self.now.up != "SQLSTATE" else P("the error {0}", self.quoted(self.next() and self.next()))
        if self.take("USING"):
            more = []
            while not self.ended():
                name = self.next().text
                self.next()
                more.append(set_to(name, self.value()))
                if not self.take(","):
                    break
            what = P("{0} filled in with {1}", what, listed(more))
        if level in (None, "EXCEPTION"):
            return self.say(start, P("Stop with {0}", what), steps, "Exit")
        self.say(start, P("Report {0}", what), steps)

    def do_raiserror(self, steps):
        start = self.i
        self.i += 1
        bracketed = self.take("(")
        args = self.many(self.value, ")")
        if bracketed:
            self.need(")")
        severity = str(args[1]) if len(args) > 1 else "16"
        if self.take("WITH"):
            self.many(self.name)
        what = self.message(args[0], args[3:])
        self.say(start, P("Report {0}", what) if severity.isdigit() and int(severity) < 11 else P("Raise {0}", what), steps, "Action" if severity.isdigit() and int(severity) < 11 else "Exit")

    def do_throw(self, steps):
        start = self.i
        self.i += 1
        if self.ended() or self.one("END") or self.new_line():
            return self.say(start, P("Raise the same error again"), steps, "Exit")
        args = self.many(self.value)
        self.say(start, P("Stop with {0}", self.message(args[1] if len(args) > 1 else args[0], [])), steps, "Exit")

    def do_signal(self, steps):
        start = self.i
        again = self.next().up == "RESIGNAL"
        if self.take("SQLSTATE"):
            self.take("VALUE")
            what = P("the error {0}", self.value())
        else:
            what = self.name() if self.is_name() else P("an error")
        if self.take("SET"):
            what = P("{0} with {1}", what, listed(self.many(self.setting)))
        self.say(start, P("Raise the same error again") if again and self.i == start + 1 else P("Stop with {0}", what), steps, "Exit")

    do_resignal = do_signal

    # Calls
    def using(self):
        """INTO and USING behind a query that is put together while running."""
        extra = []
        while self.one("INTO", "USING", "BULK", "RETURNING"):
            word = self.next().up
            if word == "BULK":
                self.need("COLLECT")
                continue
            self.take("STRICT")
            if word == "RETURNING":
                continue
            values = []
            while True:
                self.take("OUT") or self.take("IN")
                values.append(self.value())
                if not self.take(","):
                    break
            extra.append(P("put the result into {0}", listed(values)) if word == "INTO" else P("using the values {0}", listed(values)))
        return extra

    def run(self):
        """EXEC procedure @a = 1, @b = 2 OUTPUT"""
        start = self.i
        self.i += 1
        into = None
        if self.at("(") or self.now.kind == "string" or self.dialect in ("postgres", "oracle") and not self.at("IMMEDIATE") and self.routine:
            words = P("Run the statement in {0}", self.bare(self.value()))
            for e in self.using():
                words = P("{0}, {1}", words, e)
            if self.take("AT"):
                words = P("{0} on {1}", words, self.name())
            return self.bit(start, words)
        if self.take("IMMEDIATE"):
            words = P("Run the statement in {0}", self.bare(self.value()))
            for e in self.using():
                words = P("{0}, {1}", words, e)
            return self.bit(start, words)
        if self.now.kind == "var" and self.ahead().up == "=":
            into = self.next().text
            self.i += 1
        name = self.name()
        if self.at("USING"):
            words = P("Run the prepared statement {0}", name)
            for e in self.using():
                words = P("{0}, {1}", words, e)
            return self.bit(start, words)
        if self.at("("):
            args = self.arguments()
        else:
            args = []
            while not self.ended() and not self.new_line() and not self.one("WITH", "END", "ELSE", "AS", "AT"):
                if self.now.kind == "var" and self.ahead().up == "=":
                    key = self.next().text
                    self.i += 1
                    args.append(set_to(key, self.value()))
                else:
                    args.append(self.value())
                if self.take("OUTPUT") or self.take("OUT"):
                    args[-1] = P("{0} (filled in by it)", args[-1])
                if not self.take(","):
                    break
        if self.take("WITH"):
            self.many(self.name)
        self.calls.append((name, len(args), self.t[start].line))
        if name.lower().rsplit(".", 1)[-1] == "sp_executesql" and args:
            words = P("Run the statement in {0}", args[0])
            words = P("{0}, {1}", words, P("using the values {0}", listed(args[1:]))) if args[1:] else words
        else:
            words = P("Call {0} with {1}", name, listed(args)) if args else P("Call {0}", name)
        return self.bit(start, P("{0}, {1}", words, P("put the result into {0}", into)) if into else words)

    def do_reset(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        self.say(start, P("Set every setting back to its usual value") if name.upper() == "ALL" else P("Set {0} back to its usual value", name), steps)

    def do_move(self, steps):
        start = self.i
        self.i += 1
        at = self.i
        while not self.ended() and not (self.ahead().up in (";", "") or self.ahead().kind == "end"):
            self.next()
        how = self.source(at, self.i - 1) if self.i > at else ""
        name = self.name()
        self.say(start, P("Move to another row of {0}: {1}", name, code(how)) if how else P("Move to the next row of {0}", name), steps)

    def do_revert(self, steps):
        self.i += 1
        self.say(self.i - 1, P("Go back to the rights from before"), steps)

    def do_exec(self, steps):
        if self.ahead().up == "AS" and self.ahead(2).up in ("USER", "LOGIN", "CALLER", "OWNER", "SELF"):
            start = self.i
            self.i += 3
            who = self.value() if self.take("=") else self.t[self.i - 1].text
            while not self.ended() and not self.new_line():
                self.next()
            return self.say(start, P("Go on with the rights of {0}", who), steps)
        if self.dialect == "oracle" and self.ahead().kind == "var":  # SQL*Plus: EXEC :x := 1
            self.i += 1
            return self.other(steps)
        self.put(self.run(), steps)

    do_execute = do_exec

    def do_call(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        args = self.arguments() if self.at("(") else []
        self.calls.append((name, len(args), self.t[start].line))
        self.say(start, P("Call {0} with {1}", name, listed(args)) if args else P("Call {0}", name), steps)

    def do_perform(self, steps):
        start = self.i
        kept = self.now
        self.t[self.i] = Token("word", "SELECT", kept.line, kept.start)
        try:
            bits = self.query()
        finally:
            self.t[start] = kept
        only = bits[0].words
        if len(bits) == 1 and isinstance(only, Phrase) and only.key == "Look up {0}" and isinstance(only.parts[0], Phrase) and only.parts[0].key.startswith("the result of calling"):
            bits[0].words = P({"the result of calling {0} with {1}": "Call {0} with {1}", "the result of calling {0}": "Call {0}"}[only.parts[0].key], *only.parts[0].parts)
        self.show(bits, steps, self.before())

    def other(self, steps):
        """A value put into a variable, or a procedure called by its name alone."""
        start = self.i
        try:
            target = self.name_with_place()
        except Stuck:  # not a place in a list, but a call
            self.i = start
            target = self.name()
        while self.at("["):
            self.i += 1
            target = P("the entry at {0} in {1}", self.value(), target)
            self.need("]")
            if self.take("."):
                target = P("{1} of {0}", target, self.name())
        if self.take(":=") or self.dialect in ("postgres", "any") and self.routine and self.take("="):
            return self.say(start, P("Set {0} to {1}", target, self.bare(self.value())), steps)
        self.i = start
        name = self.name()
        if not (self.routine or self.dialect == "oracle") or not (self.at("(") or self.ended()):
            raise Stuck(name)
        args = self.arguments() if self.at("(") else []
        more = None
        while self.at(".") and self.is_name(self.ahead()):  # ut.expect(a).to_equal(b)
            more = more or (P("Call {0} with {1}", name, listed(args)) if args else P("Call {0}", name))
            self.i += 1
            does, given = self.name(), self.arguments() if self.at("(") else []
            more = P("{0}, then {1}", more, P("{0} with {1}", does, listed(given)) if given else does)
        if not self.ended():
            raise Stuck(self.now.text)
        self.calls.append((name, len(args), self.t[start].line))
        if more:
            return self.say(start, more, steps)
        if name.upper() in ("DBMS_OUTPUT.PUT_LINE", "DBMS_OUTPUT.PUT") and len(args) == 1:
            return self.say(start, P("Print {0}", args[0]), steps)
        if name.upper() == "RAISE_APPLICATION_ERROR" and len(args) > 1:
            return self.say(start, P("Stop with {0}", self.message(args[1], [])), steps, "Exit")
        self.say(start, P("Call {0} with {1}", name, listed(args)) if args else P("Call {0}", name), steps)

    # Variables
    def do_declare(self, steps):
        start = self.i
        self.i += 1
        if self.now.kind == "var" or self.ahead().up in ("CURSOR", "INSENSITIVE", "SCROLL", "NO", "BINARY") and (self.dialect in ("tsql", "mysql", "any") or not self.routine) or self.dialect == "mysql":
            return self.variables_here(start, steps)
        self.r.cover(self.t[start].line, self.t[start].line)
        self.declarations(steps, "BEGIN")
        self.do_begin(steps)

    def variables_here(self, start, steps):
        if self.one("CONTINUE", "EXIT", "UNDO") and self.ahead().up == "HANDLER":
            stay = self.next().up == "CONTINUE"
            self.i += 1
            self.need("FOR")
            kinds = []
            while True:
                kind = self.next()
                text = kind.text
                if kind.up == "SQLSTATE":
                    self.take("VALUE")
                    text += " " + self.next().text
                elif kind.up == "NOT":
                    text += " " + self.next().text
                kinds.append(P("no more rows") if text.upper() == "NOT FOUND" else P("an error") if text.upper() == "SQLEXCEPTION" else P("a warning") if text.upper() == "SQLWARNING" else text)
                if not self.take(","):
                    break
            words = P("Whenever there is {0}, do this and go on" if stay else "Whenever there is {0}, do this and stop", self.or_list(kinds))
            self.put(self.bit(start, words, "Catch"), steps)
            with steps.inside(words):
                return self.known(steps)
        at = start
        while True:
            names = []
            while True:
                names.append(self.name())
                if self.dialect == "mysql" and self.take(","):
                    continue
                break
            if self.take("CONDITION", "FOR"):
                while not self.ended():
                    self.next()
                return self.say(start, P("Give an error the name {0}", names[0]), steps, "Prepare")
            while any(self.ahead(k).up == "CURSOR" for k in range(1, 6)) and self.one("INSENSITIVE", "SCROLL", "NO", "BINARY", "LOCAL", "GLOBAL", "FAST_FORWARD", "STATIC", "FORWARD_ONLY", "READ_ONLY", "SENSITIVE", "ASENSITIVE"):
                self.i += 1
            if self.at("CURSOR") and self.ahead().up not in (",", ";"):
                self.i += 1
                return self.cursor(start, names[0], steps)
            self.take("AS")
            if self.at("TABLE"):
                self.i += 1
                self.put(self.bit(at, P("Keep a small table called {0}", names[0]), "Prepare"), steps)
                self.made.add(names[0].lower())
                with steps.inside():
                    self.columns(steps, names[0])
            else:
                kind = self.type()
                words = P("Keep {0} in {1}", kind, listed(names))
                if self.take("=") or self.take("DEFAULT") or self.take(":="):
                    words = P("{0}, starting with {1}", words, self.bare(self.value()))
                self.put(self.bit(at, words, "Prepare"), steps)
            at = self.i
            if not self.take(","):
                return

    def cursor(self, start, name, steps):
        """A query whose rows are fetched one by one."""
        while not self.one("FOR", "IS") and not self.ended():
            self.skip() if self.at("(") else self.next()
        self.i += 1
        if self.now.kind == "word" and not self.query_follows():
            self.say(start, P("{0} goes through the rows of {1} one by one", name, self.name()), steps, "Prepare")
            return
        bits = self.query()
        self.put(Bit(P("{0} goes through the rows of this query one by one", name), self.t[start].line, self.t[start].line, tag="Prepare"), steps)
        with steps.inside():
            self.show(bits, steps, self.before())
        if self.take("FOR", "UPDATE") or self.take("FOR", "READ", "ONLY"):
            if self.take("OF"):
                self.many(self.name)

    def declarations(self, steps, *stops):
        """The variables, cursors and types at the beginning of a block."""
        while not self.one(*stops) and self.now is not self.done and self.now.kind != "go":
            start = self.i
            if self.at(";") or self.at("DECLARE"):
                self.i += 1
                continue
            try:
                while self.one("MEMBER", "STATIC", "OVERRIDING", "MAP", "ORDER", "CONSTRUCTOR", "FINAL", "NOT", "INSTANTIABLE"):
                    self.i += 1
                if self.one("PROCEDURE", "FUNCTION"):
                    self.inner_routine(steps)
                    continue
                self.declaration(start, steps)
                if not self.ended():
                    self.leftover(self.i, steps)
            except Stuck:
                self.r.later = []
                self.leftover(start if len(steps.rows) == 0 or self.i <= start else self.i, steps)
            self.take(";")
            if self.i == start:
                self.i += 1

    def declaration(self, start, steps):
        if self.take("CURSOR"):
            return self.cursor(start, self.name(), steps)
        if self.take("PRAGMA"):
            name = self.name()
            while not self.ended():
                self.next()
            return self.say(start, P("With the setting {0}", name), steps, "Prepare")
        if self.at("TYPE") or self.at("SUBTYPE"):
            self.i += 1
            name = self.name()
            self.need("IS")
            if self.take("RECORD"):
                self.need("(")
                fields = []
                while not self.at(")"):
                    fields.append(P("{0} ({1})", self.name(), self.type()))
                    if self.take(":=") or self.take("DEFAULT"):
                        self.value()
                    if not self.take(","):
                        break
                self.need(")")
                return self.say(start, P("Define the type {0} with {1}", name, few(fields, 12)), steps, "Prepare")
            if self.take("TABLE", "OF"):
                kind = P("a list of {0}", self.type())
                self.take("NOT", "NULL")
                if self.take("INDEX", "BY"):
                    kind = P("{0}, found by {1}", kind, self.type())
            elif self.take("REF", "CURSOR"):
                kind = P("cursor")
                if self.take("RETURN"):
                    self.type()
            else:
                kind = self.type()
                if self.take("OF"):
                    kind = P("a list of {0}", self.type())
            return self.say(start, P("Define the type {0}: {1}", name, kind), steps, "Prepare")
        name = self.name()
        if self.take("ALIAS", "FOR"):
            return self.say(start, P("{0} is another name for {1}", name, self.next().text), steps, "Prepare")
        if self.take("EXCEPTION"):
            return self.say(start, P("Give an error the name {0}", name), steps, "Prepare")
        while self.one("NO", "SCROLL"):
            self.i += 1
        if self.at("CURSOR"):
            self.i += 1
            return self.cursor(start, name, steps)
        fixed = self.take("CONSTANT")
        words = P("Keep {0} in {1}", self.type(), name)
        self.take("NOT", "NULL")
        if self.take(":=") or self.take("DEFAULT") or self.take("="):
            words = P("{0}, starting with {1}", words, self.bare(self.value()))
        self.say(start, P("{0} (it never changes)", words) if fixed else words, steps, "Prepare")

    def do_set(self, steps):
        start = self.i
        self.i += 1
        scope = self.next().up if self.one("GLOBAL", "SESSION", "LOCAL", "PERSIST") and self.ahead().up != "=" else None
        if self.now.kind == "var" and self.ahead().up == "=" and self.ahead(2).up == "CURSOR":
            name = self.next().text
            self.i += 2
            return self.cursor(start, name, steps)
        if self.now.kind == "var" and self.ahead().up == "." and self.ahead(3).up == "(":  # SET @x.modify('…')
            name = self.next().text
            self.i += 1
            does = self.next().text
            return self.say(start, P("Call {0} on {1} with {2}", does, name, listed(self.arguments())), steps)
        if self.now.kind == "var" or self.dialect == "mysql" and self.ahead().up in ("=", ":=", ".") and not self.one("NAMES"):
            while True:
                at = self.i
                b = self.bit_of(at, self.setting)
                if isinstance(b.words, Phrase) and b.words.key == "{0} set to {1}":
                    b.words = P("Set {0} to {1}", *b.words.parts)
                b.first = min(b.first, self.t[start].line) if at == start + 1 else b.first
                self.put(b, steps)
                if not self.take(","):
                    return
        if self.one("TRANSACTION") or self.at("CHARACTERISTICS"):
            at = self.i + 1
            while not self.ended() and not self.new_line():
                self.next()
            return self.say(start, P("How strictly this transaction is kept apart from others: {0}", code(self.source(at))), steps, "Prepare")
        name = self.name()
        while self.now.kind == "word" and self.now.up not in ("TO", "ON", "OFF", "DEFAULT", "NULL", "NONE") and not self.new_line() and self.now.last == self.t[start].line and name.upper() not in ("NAMES", "ROLE"):
            name += " " + self.next().text
        self.take("=") or self.take("TO")
        at = self.i
        while not self.ended() and not self.new_line() and self.now.last == self.t[start].line:
            self.next()
        value = self.source(at)
        words = {"ON": P("Switch on the setting {0}", name), "OFF": P("Switch off the setting {0}", name)}.get(value.upper()) or (P("Set the setting {0} to {1}", name, one_line(value)) if value else P("Use the setting {0}", name))
        self.say(start, words, steps, "Prepare")
        del scope

    def do_get(self, steps):
        start = self.i
        self.i += 1
        while self.one("CURRENT", "STACKED", "DIAGNOSTICS", "CONDITION") or self.now.kind == "number":
            self.i += 1
        pairs = self.many(lambda: (self.name(), self.next(), self.next().text))
        self.say(start, listed([P("Set {0} to {1}", a, P("the number of rows just affected") if c.upper() == "ROW_COUNT" else c) for a, _, c in pairs]), steps)

    def do_assert(self, steps):
        start = self.i
        self.i += 1
        words = P("Stop with an error unless {0}", self.bare(self.value()))
        if self.take(","):
            self.value()
        self.say(start, words, steps, "Check")

    # Cursors
    def do_open(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        if self.at("("):
            self.arguments()
        if self.take("FOR"):
            if self.take("EXECUTE"):
                words = P("Open {0} on the rows of {1}", name, P("the query in {0}", self.value()))
                self.using()
                return self.say(start, words, steps)
            if not self.query_follows():
                words = P("Open {0} on the rows of {1}", name, P("the query in {0}", self.value()))
                self.using()
                return self.say(start, words, steps)
            bits = self.query()
            self.put(Bit(P("Open {0} on the rows of this query", name), self.t[start].line, self.t[start].line), steps)
            with steps.inside():
                return self.show(bits, steps, self.before())
        self.say(start, P("Open {0}, to go through its rows", name), steps)

    def do_fetch(self, steps):
        start = self.i
        self.i += 1
        while self.one("NEXT", "PRIOR", "FIRST", "LAST", "ABSOLUTE", "RELATIVE", "FORWARD", "BACKWARD", "FROM", "IN") or self.now.kind == "number":
            self.i += 1
        name = self.name()
        many = self.take("BULK", "COLLECT")
        words = P("Get the next row of {0}", name)
        if self.take("INTO"):
            names = listed(self.many(self.name_with_place))
            words = P("Get all rows of {0} into {1}", name, names) if many else P("Get the next row of {0} into {1}", name, names)
        if self.take("LIMIT"):
            words = P("{0}, at most {1} rows", words, self.value())
        self.say(start, words, steps)

    def do_close(self, steps):
        start = self.i
        self.i += 1
        self.say(start, P("Close {0}", self.name()), steps)

    def do_deallocate(self, steps):
        start = self.i
        self.i += 1
        self.take("PREPARE")
        self.say(start, P("Close {0}", self.name()), steps)

    def do_prepare(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        if self.at("("):
            self.skip()
        if self.take("FROM"):
            return self.say(start, P("Prepare the statement in {0} under the name {1}", self.value(), name), steps, "Prepare")
        self.need("AS")
        self.say(start, P("Prepare this statement under the name {0}", name), steps, "Prepare")
        with steps.inside():
            self.known(steps)

    # Transactions
    def ends(self, steps, words):
        start = self.i
        self.i += 1
        while not self.ended() and self.one("TRAN", "TRANSACTION", "WORK", "AND", "NO", "CHAIN", "PREPARED", "WITH") or self.now.kind in ("var", "word", "name") and self.ahead(-1).up in ("TRAN", "TRANSACTION") and not self.new_line() and self.now.up not in BEGINNINGS:
            self.i += 1
        if self.at("TO"):
            self.i += 1
            self.take("SAVEPOINT")
            words = P("Undo the changes made since the point {0}", self.name())
        self.say(start, words, steps)

    def do_commit(self, steps):
        self.ends(steps, P("Keep all changes made since the transaction started"))

    def do_rollback(self, steps):
        self.ends(steps, P("Undo all changes made since the transaction started"))

    do_abort = do_rollback

    def do_end(self, steps):
        start = self.i
        self.i += 1
        if not self.ended():
            raise Stuck("END")
        self.say(start, P("Keep all changes made since the transaction started"), steps)

    def do_savepoint(self, steps):
        start = self.i
        self.i += 1
        self.say(start, P("Remember this point as {0}, to come back to", self.name()), steps)

    def do_save(self, steps):
        self.i += 1
        self.do_savepoint(steps)

    def do_release(self, steps):
        start = self.i
        self.i += 1
        self.take("SAVEPOINT")
        self.say(start, P("Forget the point {0}", self.name()), steps)

    def do_start(self, steps):
        start = self.i
        self.i += 1
        self.need("TRANSACTION")
        while not self.ended():
            self.i += 1
        self.say(start, P("Start a transaction: from here on, all changes count together or not at all"), steps)

    def do_goto(self, steps):
        start = self.i
        self.i += 1
        self.say(start, P("Go to the place called {0}", self.name()), steps, "Exit")

    def do_waitfor(self, steps):
        start = self.i
        self.i += 1
        until = self.next().up == "TIME"
        self.say(start, P("Wait until {0}" if until else "Wait for {0}", self.value()), steps)

    # ---- Tables ----
    def rest_of(self, *stops):
        """The source of everything up to one of these words, a comma outside brackets or the end."""
        at = self.i
        while not self.ended() and not self.one(",", ")", *stops):
            self.skip() if self.at("(") else self.next()
        return self.source(at) if self.i > at else ""

    def reference(self):
        """REFERENCES table (column) ON DELETE …"""
        table = self.name()
        self.reads.setdefault(table)
        columns = []
        if self.at("("):
            self.i += 1
            columns = self.many(self.period, ")")
            self.need(")")
        words = P("must exist as {0} in {1}", listed(columns), table) if columns else P("must exist in {0}", table)
        while True:
            if self.take("ON", "DELETE") or self.take("ON", "UPDATE"):
                gone = self.ahead(-1).up == "DELETE"
                if self.take("CASCADE"):
                    words = P("{0}; deleted together with it", words) if gone else P("{0}; changed together with it", words)
                elif self.take("SET", "NULL") or self.take("SET", "DEFAULT"):
                    words = P("{0}; emptied when that is deleted", words) if gone else P("{0}; emptied when that changes", words)
                else:
                    self.take("NO", "ACTION") or self.take("RESTRICT") or self.need("CASCADE")
                    words = P("{0}, which then cannot be deleted", words) if gone else words
            elif self.take("MATCH"):
                self.next()
            elif self.take("NOT", "DEFERRABLE") or self.take("DEFERRABLE") or self.take("INITIALLY", "DEFERRED") or self.take("INITIALLY", "IMMEDIATE") or self.take("NOT", "FOR", "REPLICATION") or self.one("ENABLE", "VALIDATE", "NOVALIDATE", "RELY", "ENFORCED", "DISABLE") and self.next():
                pass
            elif self.at("NOT", "VALID"):
                self.i += 2
                words = P("{0} (rows already there are not checked)", words)
            else:
                return words

    def period(self):
        self.take("PERIOD")
        return self.key_column()

    def key_column(self):
        """A column of a key or index, perhaps with its direction."""
        words = self.sorted() if not self.at("(") else self.bare(self.sorted())
        while self.now.kind == "word" and not self.one(")", ",", "WITH", "WHERE", "INCLUDE", "USING", "ON", "WITHOUT"):
            self.name()
        if self.at("("):
            self.skip()
        if self.take("WITHOUT", "OVERLAPS"):
            words = P("{0} (without overlaps)", words)
        elif self.at("WITH") and self.ahead().kind == "sign":
            self.i += 1
            words = P("{0} compared by {1}", words, code(self.next().text))
        return words

    def key_columns(self):
        self.need("(")
        found = self.many(self.key_column, ")")
        self.need(")")
        return listed(found)

    def storage(self):
        """Settings behind a key that only say how it is stored."""
        while True:
            if self.at("WITH") and self.ahead().up == "(" or self.at("INCLUDE"):
                self.i += 1
                self.skip()
            elif self.at("ON") and self.is_name(self.ahead()) and self.ahead().up not in ("DELETE", "UPDATE"):
                self.i += 2
                if self.at("("):
                    self.skip()
            elif self.at("USING", "INDEX"):
                self.i += 2
                while self.is_name() or self.at("("):
                    self.skip() if self.at("(") else self.next()
            elif self.at("USING") and self.is_name(self.ahead()):
                self.i += 2
            elif self.one("ENABLE", "DISABLE", "VALIDATE", "NOVALIDATE", "RELY", "TABLESPACE", "COMMENT", "KEY_BLOCK_SIZE", "DEFERRABLE", "INITIALLY", "VISIBLE", "INVISIBLE"):
                if self.next().up in ("TABLESPACE", "COMMENT", "INITIALLY", "KEY_BLOCK_SIZE"):
                    self.take("=")
                    self.next()
            else:
                return

    def rule(self):
        """A rule for a whole table: a key, a check."""
        name = self.name() if self.take("CONSTRAINT") and not self.one("PRIMARY", "UNIQUE", "FOREIGN", "CHECK") else None
        if self.take("PRIMARY", "KEY"):
            self.take("CLUSTERED") or self.take("NONCLUSTERED")
            if self.at("USING", "INDEX"):
                self.storage()
                return P("The index {0} identifies each row", name or "?")
            words = P("Each row is identified by {0}", self.key_columns())
        elif self.take("UNIQUE"):
            while self.one("KEY", "INDEX", "CLUSTERED", "NONCLUSTERED"):
                self.i += 1
            if self.now.kind != "sign":
                name = self.name()
            words = P("No two rows may have the same {0}", self.key_columns())
        elif self.take("FOREIGN", "KEY"):
            if not self.at("("):
                name = self.name()
            columns = self.key_columns_with_period()
            self.need("REFERENCES")
            words = P("{0} {1}", columns, self.reference())
        elif self.take("CHECK"):
            self.need("(")
            words = P("Every row must meet this: {0}", self.bare(self.value()))
            self.need(")")
            if self.take("NOT", "VALID"):
                words = P("{0} (rows already there are not checked)", words)
        elif self.take("EXCLUDE"):
            if self.take("USING"):
                self.name()
            words = P("No two rows may match in {0}", self.key_columns())
        elif self.take("NOT", "NULL"):
            words = P("{0} must be filled in", self.name())
        elif self.take("DEFAULT"):  # SQL Server: ADD CONSTRAINT x DEFAULT (0) FOR column
            value = self.bare(self.value())
            self.need("FOR")
            words = P("{0} starts as {1}", self.name(), value)
        else:
            raise Stuck(self.now.text)
        self.storage()
        return P("{0} (called {1})", words, name) if name else words

    def key_columns_with_period(self):
        self.need("(")
        found = self.many(self.period, ")")
        self.need(")")
        return listed(found)

    def described(self):
        """Everything behind a column's name: its type and rules. Returns the words and the bare type."""
        kind = None
        if not self.one("AS", "GENERATED", "PRIMARY", "NOT", "NULL", "DEFAULT", "UNIQUE", "CHECK", "REFERENCES", ",", ")", "CONSTRAINT"):
            kind = self.type()
        parts = [kind] if kind else []
        while not self.one(",", ")") and not self.ended() and not self.new_line():
            at = self.i
            if self.take("CONSTRAINT"):
                self.name()
            if self.take("NOT", "NULL"):
                parts.append(P("must be filled in"))
            elif self.take("NULL"):
                parts.append(P("may stay empty"))
            elif self.take("DEFAULT") or self.take("ON", "NULL") and False:
                self.take("ON", "NULL")
                parts.append(P("starts as {0}", self.bare(self.value(3))))
            elif self.take("PRIMARY", "KEY") or self.take("KEY"):
                self.take("CLUSTERED") or self.take("NONCLUSTERED") or self.take("ASC") or self.take("DESC")
                parts.append(P("identifies each row"))
                self.storage() if not self.at("ON") else None
            elif self.take("UNIQUE"):
                self.take("KEY")
                parts.append(P("different in every row"))
            elif self.take("INDEX"):
                if self.now.kind != "sign":
                    self.name()
                self.storage()
                parts.append(P("found quickly"))
            elif self.one("AUTO_INCREMENT", "AUTOINCREMENT"):
                self.i += 1
                parts.append(P("counts up by itself"))
            elif self.take("IDENTITY"):
                if self.at("("):
                    self.skip()
                self.take("NOT", "FOR", "REPLICATION")
                parts.append(P("counts up by itself"))
            elif self.one("GENERATED", "AS"):
                while self.one("GENERATED", "ALWAYS", "BY", "DEFAULT", "ON", "NULL"):
                    self.i += 1
                if self.take("AS", "ROW"):
                    self.next()
                    self.take("HIDDEN")
                    parts.append(P("filled in by the database"))
                    continue
                self.need("AS")
                if self.take("IDENTITY"):
                    if self.at("("):
                        self.skip()
                    parts.append(P("counts up by itself"))
                else:
                    parts.append(P("always worked out as {0}", self.bare(self.value())))
                    while self.one("STORED", "VIRTUAL", "PERSISTED"):
                        self.i += 1
            elif self.take("REFERENCES"):
                parts.append(self.reference())
            elif self.take("CHECK"):
                self.need("(")
                parts.append(P("must meet this: {0}", self.bare(self.value())))
                self.need(")")
            elif self.take("COMMENT"):
                self.take("=")
                parts.append(P("described as {0}", self.quoted(self.next())))
            elif self.take("ON", "UPDATE"):
                parts.append(P("set to {0} whenever the row changes", self.value(5)))
            elif self.take("COLLATE"):
                parts.append(P("compared by the rules of {0}", self.name()))
            elif self.at("CHARACTER", "SET") or self.at("CHARSET"):
                self.i += 1 + self.at("CHARACTER", "SET")
                self.name()
            elif self.one("ENABLE", "DISABLE", "ROWGUIDCOL", "SPARSE", "VISIBLE", "INVISIBLE", "DEFERRABLE", "INITIALLY", "DEFERRED", "IMMEDIATE", "VALIDATE", "NOVALIDATE", "VIRTUAL", "STORED", "ASC", "DESC", "STORAGE", "COMPRESSION", "FIRST", "AFTER", "USING", "WITH", "HIDDEN", "MASKED", "INCLUDE"):
                word = self.next().up
                if word in ("STORAGE", "COMPRESSION", "AFTER"):
                    self.next()
                elif word in ("USING", "WITH", "MASKED"):
                    self.rest_of()
            if self.i == at:
                raise Stuck(self.now.text)
        words = parts[0] if parts else P("any value")
        for p in parts[1:]:
            words = P("{0}, {1}", words, p)
        return words, kind or ""

    def columns(self, steps, table):
        """The list of columns and rules of a table, a line for each. Returns the columns for the overview."""
        self.need("(")
        found = []
        while not self.at(")"):
            start = self.i
            if self.now is self.done:
                raise Stuck(")")
            try:
                if self.one("CONSTRAINT", "PRIMARY", "FOREIGN", "CHECK", "EXCLUDE") or self.at("UNIQUE") and self.ahead().up in ("(", "KEY", "INDEX", "CLUSTERED", "NONCLUSTERED") or self.at("UNIQUE") and self.ahead(2).up == "(":
                    words = self.rule()
                elif self.one("KEY", "INDEX", "FULLTEXT", "SPATIAL") and (self.ahead().up == "(" or self.ahead(2).up == "(" or self.ahead().up in ("KEY", "INDEX")):
                    while self.one("KEY", "INDEX", "FULLTEXT", "SPATIAL"):
                        self.i += 1
                    name = self.name() if self.now.kind != "sign" else None
                    if self.take("USING"):
                        self.next()
                    words = P("Find rows quickly by {0}", self.key_columns())
                    words = P("{0} (called {1})", words, name) if name else words
                    self.storage()
                elif self.take("LIKE"):
                    words = P("The same columns as {0}", self.name())
                    self.rest_of()
                elif self.at("PERIOD") and self.ahead().up == "FOR":
                    self.rest_of()
                    words = P("The time for which each row holds: {0}", code(self.source(start)))
                elif self.one("MEMBER", "STATIC", "OVERRIDING", "MAP", "CONSTRUCTOR", "FINAL") or self.at("NOT") and self.ahead().up in ("FINAL", "INSTANTIABLE"):
                    while not self.one("FUNCTION", "PROCEDURE"):
                        self.next() if not self.ended() else self.need("FUNCTION")
                    self.i += 1
                    words = P("It offers {0}", self.name())
                    self.rest_of()
                elif self.one("SUPPLEMENTAL"):
                    self.rest_of()
                    words = P("With the setting {0}", code(self.source(start)))
                else:
                    name = self.name()
                    about, kind = self.described()
                    found.append((name, str(kind), (self.t[start].line, self.before())))
                    words = P("{0}: {1}", name, about)
                self.put(self.bit(start, words, "Prepare"), steps)
                if not self.one(",", ")"):
                    raise Stuck(self.now.text)
            except Stuck:
                self.r.later = []
                self.i = max(self.i, start)
                begin = self.i if self.i > start and steps.rows and steps.rows[-1]["line"] == self.t[start].line else start
                self.i = begin
                self.rest_of()
                if self.i == begin:
                    if self.ended() and self.i > start:
                        self.unclosed(steps, ")")
                    raise
                self.unknown(begin, steps)
            self.take(",")
        self.r.cover(self.line(), self.line())
        self.need(")")
        return found

    def options(self, steps, words="With the settings {0}"):
        """What is left of a statement and only says how something is stored."""
        start = self.i
        while not self.ended() and not self.new_line():
            self.next()
        if self.i > start:
            self.say(start, P(words, code(self.source(start), 160)), steps, "Prepare")

    def create_table(self, start, steps, kind):
        exists = self.take("IF", "NOT", "EXISTS")
        name = self.name()
        self.title = name
        self.changes.setdefault(name)
        words = P({"temporary": "Make the temporary table {0}", "outside": "Make {0}, a table that shows data from elsewhere"}.get(kind, "Make the table {0}"), name)
        words = P("{0}, unless it is already there", words) if exists else words
        if self.take("PARTITION", "OF"):
            whole = self.name()
            self.say(start, P("{0}, a part of {1}", words, whole), steps, "Prepare")
            return self.options(steps, "It holds the rows {0}")
        self.say(start, words, steps, "Prepare")
        found = []
        self.obvious = True
        with steps.inside():
            if self.take("LIKE") or self.at("(") and self.ahead().up == "LIKE" and self.take("("):
                self.take("LIKE")
                at = self.i - 1
                self.say(at, P("The same columns as {0}", self.name()), steps, "Prepare")
                self.rest_of()
                self.take(")")
            elif self.at("(") and not self.query_follows():
                found = self.columns(steps, name)
            if self.at("AS") or self.query_follows():
                self.take("AS")
                self.do_query(steps)
                self.take("WITH", "DATA") or self.take("WITH", "NO", "DATA")
            while not self.ended() and not self.new_line():
                at = self.i
                if self.take("INHERITS"):
                    self.need("(")
                    self.say(at, P("With all the columns of {0}", listed(self.many(self.name, ")"))), steps, "Prepare")
                    self.need(")")
                elif self.take("PARTITION", "BY"):
                    how = self.next().text
                    self.say(at, P("Split into parts by {0}", code(f"{how} {self.partition_key()}")), steps, "Prepare")
                    if self.at("("):
                        more = self.i
                        self.skip()
                        self.say(more, P("The parts: {0}", code(self.source(more), 160)), steps, "Prepare")
                else:
                    before = self.i
                    while not self.ended() and not self.at("PARTITION") and not (self.at("AS") and self.query_follows(1)) and not self.new_line():
                        self.skip() if self.at("(") else self.next()
                    if self.at("AS"):
                        self.say(before, P("With the settings {0}", code(self.source(before), 160)), steps, "Prepare") if self.i > before else None
                        self.i += 1
                        self.do_query(steps)
                    elif self.i == before:
                        self.options(steps)
                    else:
                        self.say(before, P("With the settings {0}", code(self.source(before), 160)), steps, "Prepare")
        if found:
            self.r.type(name, (self.t[start].line, self.before()), found)

    def partition_key(self):
        at = self.i
        while not self.at("(") and not self.ended():
            self.next()
        self.skip()
        return self.source(at)

    # ---- CREATE, ALTER, DROP ----
    title = None  # the name a statement gives its section

    def kind_here(self):
        """TABLE, MATERIALIZED VIEW … at this place; the reader moves past it."""
        for n in (3, 2, 1):
            words = " ".join(self.ahead(k).up for k in range(n))
            if words in KINDS:
                self.i += n
                return words
        raise Stuck(self.now.text)

    def do_create(self, steps):
        start = self.i
        self.i += 1
        marks = []
        while self.one("OR", "REPLACE", "ALTER", "TEMP", "TEMPORARY", "GLOBAL", "LOCAL", "UNLOGGED", "UNIQUE", "CLUSTERED", "NONCLUSTERED", "FULLTEXT", "SPATIAL", "BITMAP", "EDITIONABLE", "NONEDITIONABLE", "FORCE", "NO", "ALGORITHM", "DEFINER", "SQL",
                       "CONSTRAINT", "PRIVATE", "PUBLIC", "EXTERNAL", "COLUMNSTORE", "RECURSIVE", "SHARED", "PRIMARY", "BIGFILE", "SMALLFILE", "XML", "TRUSTED", "PROCEDURAL", "INVOKER") and not self.at("PUBLIC", "SYNONYM"):
            word = self.next().up
            marks.append(word)
            if self.take("="):  # DEFINER = user@host, ALGORITHM = MERGE
                self.next()
                while self.now.kind == "var" or self.at("@") or self.at("(") :
                    self.skip() if self.at("(") else self.next()
                    if self.ahead(-1).up == "@":
                        self.next()
            elif word == "SQL":
                self.need("SECURITY")
                self.next()
        kind = self.kind_here()
        if kind in ("TABLE", "FOREIGN TABLE"):
            return self.create_table(start, steps, "temporary" if {"TEMP", "TEMPORARY"} & {*marks} else "outside" if kind != "TABLE" or "EXTERNAL" in marks else "")
        if kind in ("FUNCTION", "PROCEDURE", "PROC", "TRIGGER", "EVENT", "PACKAGE", "PACKAGE BODY", "TYPE BODY"):
            return self.create_routine(start, kind, steps)
        exists = self.take("IF", "NOT", "EXISTS")
        special = getattr(self, "make_" + kind.lower().replace(" ", "_"), None)
        if special:
            return special(start, steps, exists, marks)
        self.take("CONCURRENTLY")
        name = self.name() if self.is_name() or self.now.kind == "name" else self.now.text
        self.title = name
        words = P("Make the {0} {1}", P(KINDS[kind]), name)
        self.say(start, P("{0}, unless it is already there", words) if exists else words, steps, "Prepare")
        with steps.inside():
            self.options(steps)

    def make_view(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        columns = []
        if self.at("("):
            self.i += 1
            while not self.at(")"):
                columns.append(self.name())
                self.rest_of()
                if not self.take(","):
                    break
            self.need(")")
        about = self.i
        while not self.at("AS"):
            if self.ended():
                raise Stuck("AS")
            self.skip() if self.at("(") else self.next()
        about = self.source(about) if self.i > about else ""
        self.need("AS")
        words = P("Make the view {0}: a query that can be used like a table", name)
        words = P("{0}, with the columns {1}", words, few(columns, 12)) if columns else words
        words = P("{0}. {1}", words, P("With the setting {0}", code(about))) if about else words
        self.say(start, words, steps, "Prepare")
        with steps.inside():
            self.do_query(steps)
            at = self.i
            if self.at("WITH"):
                while not self.ended() and not self.new_line():
                    self.next()
                self.say(at, P("With the setting {0}", code(self.source(at))), steps, "Prepare")

    make_materialized_view = make_view

    def make_index(self, start, steps, exists, marks):
        self.take("CONCURRENTLY")
        exists |= self.take("IF", "NOT", "EXISTS")
        name = self.name() if not self.at("ON") else None
        self.title = name or "INDEX"
        if self.at("USING"):
            self.i += 2
        self.need("ON")
        self.take("ONLY")
        table = self.name()
        if self.take("USING"):
            self.name()
        columns = self.key_columns() if self.at("(") else P("every column")
        words = P("Find rows of {0} quickly by {1}", table, columns)
        self.obvious = True
        words = P("{0}; no two rows may be the same there", words) if "UNIQUE" in marks else words
        words = P("{0} (called {1})", words, name) if name else words
        self.changes.setdefault(table)
        extra = None
        while not self.ended():
            at = self.i
            if self.take("INCLUDE"):
                self.need("(")
                words = P("{0}, with {1} at hand", words, listed(self.many(self.name, ")")))
                self.need(")")
            elif self.take("WHERE"):
                extra = P("Only rows where {0}", self.bare(self.value()))
                words = P("{0}, {1}", words, self.small(extra))
            elif self.new_line():
                break
            else:
                self.storage()
                if self.i == at:
                    while not self.ended() and not self.one("WHERE", "INCLUDE") and not self.new_line():
                        self.skip() if self.at("(") else self.next()
                    words = P("{0}, with the settings {1}", words, code(self.source(at)))
        self.say(start, words, steps, "Prepare")

    def make_type(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        if self.ended():
            return self.say(start, P("Make the {0} {1}", P("type"), name), steps, "Prepare")
        if self.take("FROM"):
            words, _ = self.described()
            return self.say(start, P("Define the type {0}: {1}", name, words), steps, "Prepare")
        self.take("FORCE")
        if self.take("OID"):
            self.next()
            if self.ended():
                return self.say(start, P("Make the {0} {1}", P("type"), name), steps, "Prepare")
        if self.take("UNDER"):
            self.say(start, P("Define the type {0}, which adds to {1}", name, self.name()), steps, "Prepare")
            with steps.inside():
                self.columns(steps, name) if self.at("(") else None
                return self.options(steps)
        self.take("AS") or self.take("IS") or self.at("(") or self.need("AS")
        self.take("OBJECT")
        if self.take("ENUM"):
            self.need("(")
            return self.say(start, P("Define the type {0}: {1}", name, P("one of {0}", few(self.many(self.value, ")"), 12))), steps, "Prepare") or self.need(")")
        if self.take("TABLE") and not self.at("OF") or self.at("("):
            self.say(start, P("Define the type {0} with these parts", name), steps, "Prepare")
            with steps.inside():
                found = self.columns(steps, name)
            if found:
                self.r.type(name, (self.t[start].line, self.before()), found)
            return self.options(steps)
        if self.take("OF"):
            words = P("a list of {0}", self.type())
        else:
            words = self.type()
            words = P("a list of {0}", self.type()) if self.take("OF") else words
        self.say(start, P("Define the type {0}: {1}", name, words), steps, "Prepare")
        with steps.inside():
            self.options(steps)

    def make_domain(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        self.take("AS")
        words, _ = self.described()
        self.say(start, P("Define the type {0}: {1}", name, words), steps, "Prepare")

    def make_sequence(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        words = P("Make the counter {0}", name)
        while not self.ended() and not self.new_line():
            if self.take("START"):
                self.take("WITH")
                words = P("{0}, starting with {1}", words, self.next().text)
            elif self.take("INCREMENT"):
                self.take("BY")
                step = self.value(8)
                words = P("{0}, in steps of {1}", words, step) if str(step) != "1" else words
            else:
                self.next()
        self.say(start, words, steps, "Prepare")

    def make_synonym(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        self.need("FOR")
        self.say(start, P("{0} is another name for {1}", name, self.name()), steps, "Prepare")

    make_public_synonym = make_synonym

    def make_policy(self, start, steps, exists, marks):
        name = self.name()
        self.title = name
        self.need("ON")
        table = self.name()
        self.say(start, P("Make the access rule {0} for {1}", name, table), steps, "Prepare")
        with steps.inside():
            while not self.ended():
                at = self.i
                if self.take("USING"):
                    self.say(at, P("Only rows where {0}", self.bare(self.value())), steps, "Check")
                elif self.take("WITH", "CHECK"):
                    self.say(at, P("New rows must meet this: {0}", self.bare(self.value())), steps, "Check")
                else:
                    while not self.ended() and not self.one("USING", "WITH"):
                        self.next()
                    self.say(at, P("With the settings {0}", code(self.source(at))), steps, "Prepare")

    def do_drop(self, steps):
        start = self.i
        self.i += 1
        while self.one("TEMPORARY", "PUBLIC", "FORCE") and not self.at("PUBLIC", "SYNONYM"):
            self.i += 1
        kind = self.kind_here()
        self.take("CONCURRENTLY")
        exists = self.take("IF", "EXISTS")
        names = []
        while True:
            names.append(self.name())
            if self.at("("):
                self.skip()
            exists = self.take("IF", "EXISTS") or exists  # H2 has it behind the name
            if not self.take(","):
                break
        if self.take("ON"):
            names[-1] = P("{0} of {1}", names[-1], self.name())
        words = P("Remove the {0} {1}", P(KINDS[kind]), listed(names))
        if kind in ("TABLE", "VIEW"):
            for n in names:
                self.changes.setdefault(str(n))
        while not self.ended() and not self.new_line() and self.one("CASCADE", "RESTRICT", "PURGE", "CONSTRAINTS", "FORCE", "INCLUDING", "CONTENTS", "AND", "DATAFILES", "WITH", "KEEP"):
            if self.next().up == "CASCADE":
                words = P("{0}, and everything that depends on it", words)
        if self.at("("):
            self.skip()
        self.say(start, P("{0}, if it is there", words) if exists else words, steps, "Prepare")

    def do_alter(self, steps):
        start = self.i
        self.i += 1
        while self.one("ONLINE", "OFFLINE", "IGNORE"):
            self.i += 1
        kind = self.kind_here()
        if kind in ("FUNCTION", "PROCEDURE", "PROC", "TRIGGER", "VIEW") and self.dialect in ("tsql", "any"):
            kept = self.i
            while not self.ended() and not self.one("AS", "OWNER", "RENAME", "SET", "ENABLE", "DISABLE", "COMPILE"):
                self.skip() if self.at("(") else self.next()
            if self.at("AS"):
                self.i = kept
                return self.make_view(start, steps, False, []) if kind == "VIEW" else self.create_routine(start, kind, steps)
            self.i = kept
        exists = self.take("IF", "EXISTS")
        self.take("ONLY")
        name = self.name()
        self.title = name
        if self.at("("):
            self.skip()
        self.take("*")
        if kind == "TABLE":
            self.changes.setdefault(name)
        if self.at("ON"):
            self.i += 1
            self.name()
        if kind == "SEQUENCE" and self.take("OWNED", "BY"):
            return self.say(start, P("The counter {0} belongs to {1}", name, self.name()), steps, "Prepare")
        actions = []
        checked = False
        if self.at("WITH") and self.ahead().up in ("CHECK", "NOCHECK"):
            checked = True
            self.i += 2
        if kind not in ("TABLE", "FOREIGN TABLE", "VIEW", "MATERIALIZED VIEW", "INDEX") and not self.one("OWNER", "RENAME"):
            words = P("Change the settings of the {0} {1}", P(KINDS[kind]), name)
            at = self.i
            while not self.ended() and not self.new_line():
                self.skip() if self.at("(") else self.next()
            return self.say(start, P("{0}: {1}", words, code(self.source(at), 160)) if self.i > at else words, steps, "Prepare")
        while True:
            at = self.i
            if self.ended():
                break
            actions.append(self.bit_of(at, lambda: self.alteration(name)))
            if not self.take(","):
                break
            while self.is_name() and self.ahead(-1).up == "," and not self.one("ADD", "DROP", "ALTER", "MODIFY", "CHANGE", "ENABLE", "DISABLE", "RENAME", "OWNER", "ATTACH", "DETACH", "VALIDATE", "CONSTRAINT", "AUTO_INCREMENT", "PRIMARY", "MODIFY", "SET", "ENGINE", "COMMENT", "CONVERT", "ORDER", "ALGORITHM", "TABLESPACE", "RESET"):
                more = self.i  # SQL Server: ADD a int, b int
                column = self.name()
                about, _ = self.described()
                actions.append(self.bit(more, P("Add the column {0}: {1}", column, about)))
                self.take(",")
            if self.ahead(-1).up != ",":
                break
        head = P("Change the {0} {1}", P(KINDS[kind]), name)
        head = P("{0}, if it is there", head) if exists else head
        for a in actions:
            a.tag = "Prepare"
        if len(actions) == 1 and actions[0].last - self.t[start].line < 3 and not actions[0].apart:
            return self.put(Bit(P("{0}: {1}", head, self.small(actions[0].words)), self.t[start].line, actions[0].last, tag="Prepare"), steps)
        self.put(Bit(head, self.t[start].line, self.t[start].line, tag="Prepare", inside=actions), steps)
        del checked

    def alteration(self, table):
        """One change of ALTER TABLE."""
        if self.take("ADD"):
            bracketed = self.at("(")
            self.i += bracketed
            if self.one("CONSTRAINT", "PRIMARY", "FOREIGN", "CHECK", "EXCLUDE") or self.at("UNIQUE") or self.one("KEY", "INDEX", "FULLTEXT") and self.ahead(2).up == "(":
                if self.one("KEY", "INDEX", "FULLTEXT"):
                    while self.one("KEY", "INDEX", "FULLTEXT"):
                        self.i += 1
                    name = self.name()
                    words = P("Find rows quickly by {0}", self.key_columns())
                    words = P("{0} (called {1})", words, name)
                    self.storage()
                else:
                    words = P("Add the rule: {0}", self.rule())
            else:
                self.take("COLUMN")
                self.take("IF", "NOT", "EXISTS")
                if self.at("("):
                    self.i += 1
                    bracketed = True
                parts = []
                while True:
                    name = self.name()
                    about, _ = self.described()
                    parts.append(P("Add the column {0}: {1}", name, about))
                    if not (bracketed and self.take(",")):
                        break
                words = parts[0]
                for p in parts[1:]:
                    words = P("{0}, {1}", words, self.small(p))
            while bracketed and self.take(","):  # Oracle: ADD (CONSTRAINT …, CONSTRAINT …)
                if self.one("CONSTRAINT", "PRIMARY", "FOREIGN", "CHECK", "UNIQUE"):
                    words = P("{0}, {1}", words, P("add the rule: {0}", self.rule()))
                else:
                    name = self.name()
                    words = P("{0}, {1}", words, P("add the column {0}: {1}", name, self.described()[0]))
            if bracketed:
                self.need(")")
            return words
        if self.take("DROP"):
            if self.take("PRIMARY", "KEY"):
                return P("Remove the key that identifies each row")
            kind = "CONSTRAINT" if self.one("CONSTRAINT", "CHECK") or self.take("FOREIGN") else "INDEX" if self.one("INDEX", "KEY") else "COLUMN"
            if self.one("CONSTRAINT", "CHECK", "INDEX", "KEY", "COLUMN", "PARTITION"):
                self.i += 1
            self.take("IF", "EXISTS")
            if self.at("("):
                names = self.key_columns()
            else:
                names = self.name()
            self.take("CASCADE", "CONSTRAINTS") or self.take("CASCADE") or self.take("RESTRICT")
            return P("Remove the {0} {1}", P(KINDS[kind]), names)
        if self.one("ALTER", "MODIFY", "CHANGE"):
            word = self.next().up
            self.take("COLUMN")
            bracketed = self.take("(")
            name = self.name()
            if word == "CHANGE":
                new = self.name()
                about, _ = self.described()
                return P("Change the column {0} to {1}: {2}", name, new, about)
            if self.take("SET", "DEFAULT"):
                return P("{0} starts as {1}", name, self.bare(self.value()))
            if self.take("DROP", "DEFAULT"):
                return P("{0} no longer has a value to start with", name)
            if self.take("SET", "NOT", "NULL"):
                return P("{0} must be filled in", name)
            if self.take("DROP", "NOT", "NULL"):
                return P("{0} may stay empty", name)
            if self.take("ADD", "GENERATED"):
                self.rest_of()
                return P("{0} counts up by itself", name)
            if self.take("SET", "DATA", "TYPE") or self.take("TYPE"):
                kind = self.type()
                words = P("Change the column {0}: {1}", name, kind)
                return P("{0}, worked out as {1}", words, self.value()) if self.take("USING") else words
            if self.one("SET", "RESET", "DROP", "RESTART"):
                at = self.i
                self.rest_of()
                return P("Change the column {0}: {1}", name, code(self.source(at)))
            about, _ = self.described()
            if bracketed:
                self.need(")")
            return P("Change the column {0}: {1}", name, about)
        if self.take("OWNER", "TO"):
            return P("It now belongs to {0}", self.name())
        if self.take("RENAME"):
            if self.take("TO") or self.take("AS"):
                return P("Give it the name {0}", self.name())
            self.take("COLUMN") or self.take("CONSTRAINT") or self.take("INDEX")
            old = self.name()
            self.need("TO")
            return P("Rename {0} to {1}", old, self.name())
        if self.one("ENABLE", "DISABLE", "CHECK", "NOCHECK"):
            on = self.next().up in ("ENABLE", "CHECK")
            at = self.i
            self.rest_of()
            what = one_line(re.sub(r"(?i)^(?:TRIGGER|CONSTRAINT)\s+", "", self.source(at)))
            return P("Switch on {0}" if on else "Switch off {0}", what)
        if self.take("ATTACH", "PARTITION"):
            part = self.name()
            at = self.i
            self.rest_of()
            return P("{0} becomes a part of it, for the rows {1}", part, code(self.source(at)))
        if self.take("DETACH", "PARTITION"):
            part = self.name()
            self.rest_of()
            return P("{0} is no longer a part of it", part)
        if self.take("INHERIT"):
            return P("It gets all the columns of {0}", self.name())
        if self.take("CLUSTER", "ON"):
            return P("Its rows are stored in the order of {0}", self.name())
        if self.take("VALIDATE", "CONSTRAINT"):
            return P("Check all rows against the rule {0}", self.name())
        at = self.i
        while not self.ended() and not self.at(",") and not self.new_line():
            self.skip() if self.at("(") else self.next()
        if self.i == at:
            raise Stuck(self.now.text)
        return P("With the settings {0}", code(self.source(at), 160))

    # ---- Procedures, functions and triggers ----
    def parameters(self):
        """(words of each parameter, their names)"""
        words, names = [], []
        bracketed = self.take("(")
        while not self.at(")") and not self.ended() and not (not bracketed and self.one("AS", "WITH", "RETURNS", "FOR", "IS")):
            way = None
            if self.one("IN", "OUT", "INOUT", "VARIADIC") and self.ahead().up not in (",", ")"):
                way = self.next().up
                way = "INOUT" if way == "IN" and self.take("OUT") else way
            start = self.i
            name = self.name()
            if self.one("IN", "OUT"):  # Oracle writes the direction behind the name
                way = self.next().up
                way = "INOUT" if self.take("OUT") and way == "IN" else way
                self.take("NOCOPY")
            if self.one(",", ")") or name.upper() in ("TIMESTAMP", "CHARACTER", "DOUBLE", "TIME") and self.now.kind == "word" or self.at("[") or self.at("("):  # only a type
                self.i = start
                kind = self.type()
                name = None
            else:
                self.take("AS")
                kind = self.type()
            text = P("{0} ({1})", name, kind) if name else kind
            self.take("NULL") or self.take("NOT", "NULL")
            if self.take("=") or self.take("DEFAULT") or self.take(":="):
                text = P("{0}, normally {1}", text, self.value(3))
            if self.one("OUTPUT", "OUT", "READONLY"):
                way = "OUT" if self.next().up != "READONLY" else way
            text = P("{0}, filled in by it", text) if way in ("OUT", "INOUT") else text
            words.append(text)
            names.append(name or str(kind))
            if not self.take(","):
                break
        if bracketed:
            self.need(")")
        return words, names

    def create_routine(self, start, kind, steps):
        """CREATE FUNCTION and the like: a function of its own, with the steps of its body."""
        self.take("IF", "NOT", "EXISTS")
        if kind in ("PACKAGE", "PACKAGE BODY", "TYPE BODY"):
            return self.package(start, kind, steps)
        full = self.name()
        if self.now.up == ";" and self.ahead().kind == "number":  # numbered procedures
            self.i += 2
        name = full.rsplit(".", 1)[-1]
        inner = Steps(self.r, name)
        kept = self.reads, self.changes, self.calls, self.routine, self.made, self.block_name
        self.reads, self.changes, self.calls, self.routine, self.made = {}, {}, [], True, set()
        words = names = []
        gives = None
        top = self.t[start].line
        if kind in ("TRIGGER", "EVENT"):
            self.occasion(kind, start, inner, name)
        else:
            if self.at("(") or self.now.kind == "var":
                words, names = self.parameters()
            gives = self.header()
            self.about(inner, top, self.before(), words, gives)
            self.say_traits(inner)
        header = self.before()
        self.body(inner)
        last = max(self.before(), header)
        self.summary(inner, top)
        self.r.cover(top, header)
        record = self.r.function(name, (top, last), inner, names, f"{full}({', '.join(names)})", self.remark(start), None, None)
        self.collect(record)
        self.reads, self.changes, self.calls, self.routine, self.made, self.block_name = kept
        self.names[name.lower()] = name
        self.made_routine = True

    made_routine = False
    obvious = False  # a new table: that it "changes" itself goes without saying

    def remark(self, start):
        """The comment right above a definition."""
        at = self.t[start].start
        above = self.r.whole[max(0, at - 5000) : at].rstrip(" \t")
        m = re.search(r"((?:^[ \t]*--[^\n]*\n)+)\Z", above, re.M) or re.search(r"/\*((?:(?!\*/).)*)\*/\s*\Z", above, re.S)
        if not m:
            return None
        text = " ".join(re.sub(r"(?m)^[ \t]*(?:--+|\*+)|[-=*#]{3,}", " ", m[1]).split())
        return one_line(text, 300) if any(c.isalpha() for c in text) and not re.search(r"Copyright|ORIGINAL SOFTWARE", text) else None

    traits = ()  # [words, first line, last line] of what is said about the function being read as a whole

    def trait(self, sets=True):
        """One thing said about a function as a whole, such as whose rights it runs with. Remembers it for the steps."""
        at = self.i
        words = None
        if self.take("SECURITY", "DEFINER") or self.take("EXTERNAL", "SECURITY", "DEFINER") or self.take("SQL", "SECURITY", "DEFINER") or self.take("AUTHID", "DEFINER"):
            words = P("It runs with the rights of its owner, whoever calls it")
        elif self.take("SECURITY", "INVOKER") or self.take("EXTERNAL", "SECURITY", "INVOKER") or self.take("SQL", "SECURITY", "INVOKER") or self.take("AUTHID", "CURRENT_USER"):
            words = P("It runs with the rights of whoever calls it")
        elif self.take("EXECUTE", "AS") or self.take("EXEC", "AS"):
            who = self.next()
            words = P("It runs with the rights of whoever calls it") if who.up == "CALLER" else P("It runs with the rights of its owner, whoever calls it") if who.up == "OWNER" else \
                P("It runs with the rights of whoever created or changed it last") if who.up == "SELF" else P("It runs with the rights of {0}", code(who.text))
        elif self.take("IMMUTABLE") or self.take("DETERMINISTIC"):
            words = P("It promises to always give the same result for the same values")
        elif self.take("STABLE"):
            words = P("It promises to give the same result for the same values while one statement runs")
        elif self.take("VOLATILE") or self.take("NOT", "DETERMINISTIC"):
            words = P("Its result may differ each time, even for the same values")
        elif self.take("STRICT") or self.take("RETURNS", "NULL", "ON", "NULL", "INPUT"):
            words = P("If any value handed to it is missing (null), it does not run and gives back nothing (null)")
        elif self.take("CALLED", "ON", "NULL", "INPUT"):
            words = P("It runs even if a value handed to it is missing (null)")
        elif sets and self.at("SET") and self.ahead().kind in ("word", "name") and any(self.ahead(k).up in ("TO", "=", "FROM") for k in (2, 4)):
            self.i += 1
            while not self.one("TO", "=", "FROM"):
                self.next()
            name = self.source(at + 1, self.i)
            sign, first = self.next().up, self.i
            self.next()
            while self.take(","):
                self.next()
            words = P("While it runs, the setting {0} is {1}", code(name), code(self.source(first)) if sign != "FROM" else P("what it is right now"))
        elif sets and (self.take("SET", "ROLE") or self.take("SET", "TIME", "ZONE")):
            name = self.source(at + 1)
            first = self.i
            self.next()
            words = P("While it runs, the setting {0} is {1}", code(name), code(self.source(first)))
        elif self.take("TRANSFORM"):
            while self.take("FOR", "TYPE"):
                self.name()
                self.take(",")
            words = P("With the setting {0}", code(self.source(at)))
        elif self.at("WITH") and self.ahead().up == "(":
            self.i += 1
            self.skip()
            words = P("With the setting {0}", code(self.source(at)))
        elif self.take("PARALLEL", "SAFE"):
            words = P("The database may split a query that uses it between several helpers working at once")
        elif self.take("PARALLEL", "RESTRICTED"):
            words = P("The database may split a query that uses it between several helpers, but it runs only in the leading one")
        elif self.take("PARALLEL", "UNSAFE"):
            words = P("The database may not split a query that uses it between several helpers")
        elif self.one("COST", "ROWS") and self.ahead().kind == "number":
            word = self.next().up
            words = P("The database plans with this much work for it: {0}" if word == "COST" else "The database plans with about this many rows from it: {0}", self.next().text)
        elif self.one("COST", "ROWS", "PARALLEL", "SUPPORT", "COMMENT") and self.ahead() is not self.done:
            self.i += 1
            self.next()
            words = P("With the setting {0}", code(self.source(at)))
        elif self.take("READS", "SQL", "DATA") or self.take("MODIFIES", "SQL", "DATA") or self.take("CONTAINS", "SQL") or self.take("NO", "SQL") or self.take("NOT", "LEAKPROOF") or \
                any(self.take(w) for w in ("LEAKPROOF", "WINDOW", "SCHEMABINDING", "ENCRYPTION", "RECOMPILE", "NATIVE_COMPILATION", "PIPELINED", "RESULT_CACHE", "PARALLEL_ENABLE")):
            words = P("With the setting {0}", code(self.source(at)))
        if words is None:
            self.i = at
            return False
        self.traits = [*self.traits, (words, self.t[at].line, self.before())]
        return True

    def odd(self):
        """Something about a function that the reader does not know. It is shown as not explained."""
        at, line = self.i, self.line()
        self.skip() if self.at("(") else self.next()
        if at and self.traits and self.traits[-1][0] is None and self.traits[-1][3] == at and self.traits[-1][2] == line:  # goes on on the same line
            _, line, _, _, at = self.traits.pop()
        self.traits = [*self.traits, (None, line, self.before(), self.i, at)]

    def say_traits(self, steps):
        for words, first, last, *place in self.traits:
            if words is not None:
                steps.add("Prepare", words, (first, last))
                continue
            steps.rows.append(dict(line=first, end=last, tag="Review", body=self.r.keep(P("Not explained: {0}", code(self.source(place[1], place[0]), 120))), depth=steps.depth, when=steps.when))
            self.r.doubt()
            self.r.cover(first, last)
        self.traits = []

    def header(self):
        """What stands between the parameters and the body. Returns what a function gives back."""
        gives, self.traits = None, []
        while not self.ended() and not (self.one("AS", "IS", "BEGIN", "RETURN", "DECLARE") and not (self.at("RETURN") and self.dialect == "oracle")):
            if self.trait(self.dialect == "postgres"):
                pass
            elif self.take("RETURNS") or self.dialect == "oracle" and self.take("RETURN"):
                if self.now.kind == "var" and self.ahead().up == "TABLE":  # SQL Server: RETURNS @t TABLE (…)
                    self.made.add(self.next().text.lower())
                if self.take("TABLE"):
                    if self.at("("):
                        self.i += 1
                        parts = []
                        while not self.at(")"):
                            column = self.name()
                            about, _ = self.described()
                            parts.append(P("{0} ({1})", column, about))
                            if not self.take(","):
                                break
                        self.need(")")
                        gives = P("rows with {0}", few(parts, 12))
                    else:
                        gives = P("rows")
                elif self.take("NULL", "ON"):
                    self.need("NULL", "INPUT")
                else:
                    gives = self.type()
            elif self.at("LANGUAGE"):
                self.i += 1
                self.language = self.next().text.strip("'").lower()
            elif self.now.kind in ("word", "string", "number", "name", "var") or self.one("=", ",", "("):
                if self.take("AS") or self.one("WITH", ",", "=") and self.next():
                    pass
                elif self.now is not self.done:
                    self.odd()
            else:
                raise Stuck(self.now.text)
            if self.now.kind == "word" and self.ahead().up == ":":  # MySQL: name: BEGIN
                break
            if self.now.kind == "body" or self.new_line() and self.one("SELECT", "INSERT", "UPDATE", "DELETE", "SET", "CALL", "IF", "WHILE") and self.dialect in ("mysql", "tsql", "any"):
                break
        return gives

    language = None

    def about(self, steps, first, last, words, gives):
        text = None
        if words:
            text = P("Takes {0}", few(words, 12))
        if gives and str(gives) != "nothing":
            text = P("{0}. {1}", text, P("Gives back {0}", gives)) if text else P("Gives back {0}", gives)
        if text:
            steps.add("Prepare", text, (first, max(first, last)))

    def occasion(self, kind, start, steps, name):
        """When a trigger runs."""
        if kind == "EVENT":
            self.need("ON", "SCHEDULE")
            at = self.i
            while not self.at("DO") and not self.ended():
                self.next()
            self.need("DO")
            return self.say(start, P("Runs by itself: {0}", code(self.source(at, self.i - 1))), steps, "Prepare")
        words = []
        table = None
        if self.take("ON"):  # SQL Server names the table first
            table = self.name()
            if self.at("WITH"):
                self.i += 1
                self.many(self.name)
        moment = "AFTER"
        if self.one("BEFORE", "AFTER", "FOR"):
            moment = self.next().up
        elif self.take("INSTEAD", "OF"):
            moment = "INSTEAD"
        while True:
            t = self.next()
            if t is self.done:
                raise Stuck("ON")
            text = {"INSERT": P("rows are added"), "UPDATE": P("rows are changed"), "DELETE": P("rows are deleted"), "TRUNCATE": P("the table is emptied")}.get(t.up, t.text)
            if self.take("OF"):
                text = P("{0} is changed", listed(self.many(self.name)))
            words.append(text)
            if not (self.take("OR") or self.take(",")):
                break
        if self.take("ON"):
            if self.take("NESTED", "TABLE"):
                self.name()
                self.need("OF")
            table = self.name()
        event = self.or_list(words)
        self.changes.pop(table, None)
        base = P({"BEFORE": "Runs by itself before {0} in {1}", "INSTEAD": "Runs by itself instead, whenever {0} in {1}"}.get(moment, "Runs by itself after {0} in {1}"), event, table or "?")
        if self.at("NOT", "FOR", "REPLICATION"):
            self.i += 3
        while not self.ended() and not self.one("EXECUTE", "BEGIN", "AS", "DECLARE", "CALL"):
            if self.take("FOR"):
                self.take("EACH")
                if self.next().up == "ROW":
                    base = P("{0}, once for each row", base)
            elif self.take("WHEN"):
                base = P("{0}, if {1}", base, self.bare(self.value()))
            elif self.one("FOLLOWS", "PRECEDES"):
                self.i += 2
            elif self.take("REFERENCING"):
                while self.one("NEW", "OLD", "TABLE", "AS", "ROW") or self.is_name():
                    self.i += 1
            elif self.now.kind == "word" and self.one("NOT", "DEFERRABLE", "INITIALLY", "DEFERRED", "IMMEDIATE", "ENABLE", "DISABLE", "FROM"):
                self.i += 1
            else:
                break
        self.say(start, base, steps, "Prepare")

    def body(self, steps):
        """The steps of a function, written after AS, between BEGIN and END, or as a text of its own."""
        if self.one("EXECUTE", "EXEC") and self.ahead().up in ("FUNCTION", "PROCEDURE"):
            start = self.i
            self.i += 2
            name = self.name()
            args = self.arguments() if self.at("(") else []
            self.calls.append((name, None, self.t[start].line))
            return self.say(start, P("Call {0} with {1}", name, listed(args)) if args else P("Call {0}", name), steps)
        self.r.cover(self.line(), self.line()) if self.one("AS", "IS") else None
        self.take("AS") or self.take("IS")
        if self.at("EXTERNAL") or self.now.kind == "string":
            start = self.i
            t = self.now
            after = self.language
            for k in range(1, len(self.t) - self.i):
                if self.ahead(k).up == "LANGUAGE":
                    after = self.ahead(k + 1).text.lower().strip("'")
                if self.ahead(k).up == ";":
                    break
            text = t.text[1:-1]
            if after in ("sql", "plpgsql") and "''" not in text:
                self.next()
                t.kind, t.inner = "body", tokens(self.r.whole, self.dialect, t.start + 1, t.end - 1, t.line, self.r.trouble)
                self.inner_body(t, after, steps)
                return self.options_after(steps)
            while not self.ended():
                self.next()
            return self.say(start, P("The steps are in another program: {0}", code(self.source(start))), steps)
        if self.now.kind == "body":
            t = self.next()
            at = self.i
            language = self.language
            while not self.body_over():
                if self.take("LANGUAGE"):
                    language = self.next().text.strip("'").lower()
                elif not self.trait():
                    self.next() if self.one(",", "WITH") else self.odd()
            self.r.cover(self.t[at].line, self.before()) if self.i > at else None
            about, self.traits = self.traits, []
            self.inner_body(t, language, steps)
            self.traits = about
            return self.say_traits(steps)
        if self.at("BEGIN"):
            self.block_here(steps)
        elif self.dialect in ("oracle", "postgres") or self.dialect == "any" and not self.one("SELECT", "INSERT", "UPDATE", "DELETE", "SET", "RETURN"):
            self.declarations(steps, "BEGIN", "END")
            self.block_here(steps) if self.at("BEGIN") else self.close("END")
        elif self.dialect == "tsql" or self.dialect == "any":  # without BEGIN it goes on to the end of the batch
            while self.now is not self.done and self.now.kind not in ("go", "order"):
                if self.at(";"):
                    self.i += 1
                    continue
                self.statement(steps)
        else:
            self.statement(steps)

    def body_over(self):
        """The end of what may stand behind a body. Without its ";" the next statement still is one of its own."""
        return self.ended() or self.new_line() and self.one("CREATE", "ALTER", "DROP", "INSERT", "UPDATE", "DELETE", "SELECT", "GRANT", "COMMENT")

    def options_after(self, steps):
        at = self.i
        while not self.body_over():
            if self.take("LANGUAGE"):
                self.next()
            elif not self.trait():
                self.next() if self.one(",", "WITH") else self.odd()
        self.r.cover(self.t[at].line, self.before()) if self.i > at else None
        self.say_traits(steps)

    def block_here(self, steps):
        """BEGIN … END as the whole body."""
        first = self.line()
        self.r.cover(first, first)
        self.need("BEGIN")
        if self.at("TRY") or self.one("TRAN", "TRANSACTION"):
            self.i -= 1
            while self.now is not self.done and self.now.kind != "go":
                self.statement(steps) if not self.at(";") else self.next()
            return
        self.take("ATOMIC") or self.take("NOT", "ATOMIC")
        guarded = self.handled(self.i)
        self.block(steps, "END", "EXCEPTION")
        if guarded or self.at("EXCEPTION"):
            self.exceptions(steps)
        self.finish()
        if self.dialect == "tsql":  # more steps may follow in the same batch
            while self.now is not self.done and self.now.kind != "go":
                self.statement(steps) if not self.at(";") else self.next()

    def inner_body(self, t, language, steps):
        """The body between $$ marks: read with the same rules, on its own lines."""
        if language not in (None, "sql", "plpgsql"):
            first, last = t.line, t.last
            steps.rows.append(dict(line=first, end=last, tag="Review", body=self.r.keep(P("Not explained: the steps are written in {0}", language)), depth=steps.depth, when=steps.when))
            self.r.doubt()
            return self.r.cover(first, last)
        kept = self.t, self.i, self.done, self.runs, self.guards
        self.t, self.i, self.runs, self.guards = t.inner, 0, {}, None
        self.done = Token("end", "", t.last, t.end)
        try:
            if language == "sql":
                self.routine = False
                while self.now is not self.done:
                    self.statement(steps) if not self.at(";") else self.next()
                self.routine = True
                return
            while self.at("<<"):
                self.i += 3
            if self.at("DECLARE"):
                self.r.cover(self.line(), self.line())
                self.i += 1
                self.declarations(steps, "BEGIN")
            if self.at("BEGIN"):
                self.block_here(steps)
            self.take(";")
            while self.now is not self.done:
                self.statement(steps) if not self.at(";") else self.next()
        finally:
            self.t, self.i, self.done, self.runs, self.guards = kept

    def inner_routine(self, steps):
        """A procedure inside a package or block."""
        start = self.i
        kind = self.next().up
        kept = self.i
        name = self.name()
        words = []
        if self.at("("):
            words, _ = self.parameters()
        while not self.ended() and not self.one("IS", "AS"):
            self.skip() if self.at("(") else self.next()
        if self.ended():
            self.say(start, P("It offers {0}, which takes {1}", name, few(words, 12)) if words else P("It offers {0}", name), steps, "Prepare")
            return self.take(";")
        self.i = kept
        routine = self.routine
        self.create_routine(start, kind, steps)
        self.routine = routine
        self.take(";")

    def package(self, start, kind, steps):
        name = self.name()
        self.title = name
        while not self.one("AS", "IS"):
            if self.ended():
                raise Stuck("AS")
            self.next()
        self.i += 1
        self.say(start, P("What the package {0} offers", name) if kind == "PACKAGE" else P("The steps of the package {0}, each explained on its own", name), steps, "Prepare")
        routine, self.routine = self.routine, True
        with steps.inside():
            self.declarations(steps, "BEGIN", "END")
            if self.at("BEGIN"):
                self.block_here(steps)
            else:
                self.finish()
        self.routine = routine

    def do_do(self, steps):
        """DO $$ … $$: steps that run at once."""
        start = self.i
        self.i += 1
        if self.take("LANGUAGE"):
            self.language = self.next().text.lower()
        if self.now.kind != "body":
            return self.say(start, P("Work out {0}", listed(self.many(self.value))), steps)
        t = self.next()
        self.take("LANGUAGE") and self.next()
        self.r.cover(self.t[start].line, self.t[start].line)
        self.r.cover(t.last, t.last)
        routine, self.routine = self.routine, True
        self.inner_body(t, "plpgsql", steps)
        self.routine = routine

    def collect(self, record):
        seen = set()
        for name, count, line in self.calls:
            bare = name.rsplit(".", 1)[-1]
            if (bare, line) not in seen and re.fullmatch(r"[\w$@#]+", bare):
                seen.add((bare, line))
                record["calls"].append(dict(name=bare, line=line, usr=None, wanted=[bare], args=count if count is not None else 0))

    def summary(self, steps, line):
        """What it reads and changes, in one line at the top."""
        changes = [c for c in self.changes if c.lower() not in self.made]
        reads = [r for r in self.reads if r not in changes]
        parts = [P("reads {0}", few(reads, 8))] if reads else []
        parts += [P("changes {0}", few(changes, 8))] if changes else []
        if parts:
            text = P("In all, it {0}", listed(parts))
            steps.rows.insert(0, dict(line=line, end=line, tag="Prepare", body=self.r.keep(text), depth=0, when=""))

    # ---- Everything else a file may hold ----
    def do_comment(self, steps):
        start = self.i
        self.i += 1
        self.need("ON")
        kind = self.kind_here()
        name = self.name()
        if self.at("("):
            self.skip()
        if self.take("ON"):
            name = P("{0} of {1}", name, self.name())
        self.need("IS")
        text = self.value()
        self.say(start, P("Describe the {0} {1} as {2}", P(KINDS[kind]), name, text), steps, "Prepare")

    def rights(self, steps, words):
        start = self.i
        self.i += 1
        what = self.i
        while not self.one("ON", "TO", "FROM") and not self.ended():
            self.skip() if self.at("(") else self.next()
        text = one_line(self.source(what))
        on = None
        if self.take("ON"):
            at = self.i
            while not self.one("TO", "FROM") and not self.ended():
                self.next()
            on = one_line(self.source(at))
        if not (self.take("TO") or self.take("FROM")):
            raise Stuck(self.now.text)
        at = self.i
        while not self.ended() and not self.new_line() and not self.at("WITH"):
            self.next()
        who = one_line(self.source(at))
        at = self.i
        if self.at("WITH"):
            while not self.ended() and not self.new_line():
                self.next()
        more = self.source(at) if self.i > at else ""
        base = P(words, who, code(text))
        base = P("{0} on {1}", base, on) if on else base
        if " ".join(more.upper().split()) in ("WITH GRANT OPTION", "WITH ADMIN OPTION", "WITH ADMIN TRUE"):
            base = P("{0}. This right may be passed on to others", base)
        elif more:
            base = P("{0}. {1}", base, P("With the setting {0}", code(more)))
        self.say(start, base, steps, "Prepare")

    def do_grant(self, steps):
        self.rights(steps, "Give {0} the right {1}")

    def do_revoke(self, steps):
        self.rights(steps, "Take from {0} the right {1}")

    def do_deny(self, steps):
        self.rights(steps, "Forbid {0} the right {1}")

    def do_use(self, steps):
        start = self.i
        self.i += 1
        self.say(start, P("Work in the database {0}", self.name()), steps, "Prepare")

    def upkeep(self, steps, words):
        start = self.i
        self.i += 1
        while not self.ended() and not (self.new_line() and not self.at("WITH")):
            self.next()
        self.say(start, P(words, code(self.source(start), 120)), steps)

    def do_analyze(self, steps):
        self.upkeep(steps, "Look after the database: {0}")

    do_vacuum = do_reindex = do_optimize = do_dbcc = do_checkpoint = do_cluster = do_refresh = do_reconfigure = do_backup = do_restore = do_purge = do_flush = do_kill = do_discard = do_load = do_attach = do_detach = do_analyze

    def do_explain(self, steps):
        start = self.i
        self.i += 1
        while self.one("ANALYZE", "VERBOSE", "PLAN", "EXTENDED", "QUERY", "FOR") or self.at("("):
            self.skip() if self.at("(") else self.next()
        self.say(start, P("Show how the database would carry out this"), steps)
        with steps.inside():
            self.known(steps)

    def do_show(self, steps):
        self.upkeep(steps, "Show details of the database: {0}")

    do_describe = do_desc = do_help = do_show

    def do_pragma(self, steps):
        start = self.i
        self.i += 1
        name = self.name()
        if self.take("=") or self.at("("):
            value = self.i
            while not self.ended():
                self.next()
            return self.say(start, P("Set the setting {0} to {1}", name, one_line(self.source(value).strip("()"))), steps, "Prepare")
        self.say(start, P("Use the setting {0}", name), steps, "Prepare")

    def do_lock(self, steps):
        start = self.i
        self.i += 1
        self.take("TABLES") or self.take("TABLE")
        while not self.ended():
            self.next()
        self.say(start, P("Keep others away: {0}", code(self.source(start))), steps)

    def do_unlock(self, steps):
        start = self.i
        while not self.ended():
            self.next()
        self.say(start, P("Let others in again"), steps)

    def do_copy(self, steps):
        start = self.i
        self.i += 1
        if self.at("("):
            bits_at = self.i
            self.i += 1
            bits = self.query()
            self.need(")")
            table = P("the result of the query below")
            del bits_at
        else:
            bits = []
            table = self.name()
        if self.at("("):
            self.i += 1
            columns = listed(self.many(self.name, ")"))
            self.need(")")
        else:
            columns = None
        inwards = self.next().up == "FROM"
        where = self.next()
        while not self.ended():
            self.next()
        if inwards:
            self.changes.setdefault(str(table))
        if where.up == "STDIN" and self.ahead().kind == "data":
            data = self.ahead()
            rows = len([r for r in data.text.split("\n") if r.strip() and r.strip() != "\\."])
            words = P("Add {0} rows to {1}, filling {2}", rows, table, columns) if columns else P("Add {0} rows to {1}", rows, table)
            self.i += 2
            return self.put(Bit(words, self.t[start].line, data.last), steps)
        words = P("Fill {0} from {1}" if inwards else "Write {0} to {1}", P("{0} of {1}", columns, table) if columns else table, self.quoted(where) if where.kind == "string" else where.text)
        self.put(Bit(words, self.t[start].line, self.before()), steps)
        if bits:
            with steps.inside():
                self.show(bits, steps)


# ---- The whole file ----
ORDERS = {"\\connect": "Connect to {0}", "\\c": "Connect to {0}", "\\i": "Run the file {0}", "\\ir": "Run the file {0}", "\\echo": "Print {0}", "@": "Run the file {0}", "@@": "Run the file {0}", "start": "Run the file {0}", "prompt": "Print {0}", "connect": "Connect to {0}", "source": "Run the file {0}"}


def order(text):
    """Orders to the program that runs the file, such as \\connect or PROMPT."""
    text = text.strip()
    m = re.match(r"(@@?|\\?\w+)\s*(.*)", text, re.S)
    word, rest = (m[1].lower(), m[2]) if m else (text, "")
    if word in ("rem", "remark"):
        return None
    if word in ORDERS:
        return P(ORDERS[word], one_line(rest.rstrip(";"), 120) or P("nothing"))
    return P("An order to the program that runs this file: {0}", code(text, 120))


LITERALS = {"NULL", "TRUE", "FALSE", "DATE", "TIMESTAMP", "TIME", "TO_DATE", "TO_TIMESTAMP", "STR_TO_DATE", "CAST", "AS", "DEFAULT", "INT", "INTEGER", "NUMERIC", "TEXT", "VARCHAR", "TIMESTAMPTZ", "DATETIME", "CONVERT", "N", "UNISTR"}


def plain_rows(sql):
    """(table, columns, number of rows, where it ends) of an INSERT that only holds written-out values."""
    t, i = sql.t, sql.i
    n = len(t)
    if i + 3 >= n or t[i].up != "INSERT" or t[i + 1].up not in ("INTO", "IGNORE"):
        return None
    i += 2 + (t[i + 1].up == "IGNORE")
    table = []
    while i < n and (t[i].kind in ("word", "name") and t[i].up != "VALUES" and t[i].up != "SELECT" or t[i].up == "."):
        table.append(sql.plain(t[i]))
        i += 1
    columns = []
    if i < n and t[i].up == "(":
        i += 1
        while i < n and t[i].up != ")":
            if t[i].kind not in ("word", "name") and t[i].up != ",":
                return None
            columns += [sql.plain(t[i])] if t[i].up != "," else []
            i += 1
        i += 1
    if i >= n or t[i].up != "VALUES":
        return None
    i, rows, depth = i + 1, 0, 0
    while i < n:
        x = t[i]
        if x.up == "(":
            rows += depth == 0
            depth += 1
        elif x.up == ")":
            depth -= 1
        elif x.up == ";" and depth == 0 or x.kind in ("go", "order"):
            break
        elif x.kind == "word" and x.up not in LITERALS:
            if depth == 0 and x.up in ("INSERT",):
                break
            return None
        elif x.kind not in ("string", "number", "sign", "word"):
            return None
        i += 1
    return "".join(table), columns, rows, i


def parse(reading):
    text = "\n".join(reading.code)
    reading.whole = text
    dialect = dialect_of(text)
    found = tokens(text, dialect, trouble=reading.trouble)
    sql = Sql(reading, dialect, found)

    def pieces(some):
        for t in some:
            if t.kind == "body":
                yield from pieces(t.inner)
            elif t.kind != "go":
                yield t.line, t.last, t.text

    reading.pieces = list(pieces(found))
    small = []  # single-line statements next to each other share a section

    def hand_in():
        while small:
            group, small[:] = small[:150], small[150:]
            steps = Steps(reading, "")
            steps.rows = [r for g in group for r in g[3]]
            name = group[0][0]
            first, last = group[0][1], group[-1][2]
            reading.section(name if len(group) == 1 else P("{0} and {1} more", name, len(group) - 1), first, last, steps, group[0][4] if len(group) == 1 else P("{0} statements that follow each other", len(group)))

    while sql.now is not sql.done:
        t, start = sql.now, sql.i
        if t.up == ";" or t.kind == "go":
            sql.i += 1
            continue
        steps = Steps(reading, "")
        sql.reads, sql.changes, sql.calls, sql.title, sql.made_routine, sql.made, sql.language, sql.obvious = {}, {}, [], None, False, set(), None, False
        if t.kind == "order":
            sql.i += 1
            words = order(t.text)
            reading.cover(t.line, t.last)
            if words:
                steps.add("Prepare", words, (t.line, t.last))
                small.append((one_line(t.text, 60), t.line, t.last, steps.rows, words))
            continue
        rows = plain_rows(sql)
        if rows:
            table, columns, count, end = rows
            first = t.line
            sql.i = end
            while True:  # more rows for the same table right behind it
                kept = sql.i
                while sql.now.up == ";" or sql.now.kind == "go":
                    sql.i += 1
                more = plain_rows(sql)
                if not more or more[:2] != (table, columns):
                    sql.i = kept
                    break
                count, sql.i = count + more[2], more[3]
            if count > 1 or len(columns) > 12:
                hand_in()
                words = P("Add {0} rows to {1}, filling {2}", count, table, few(columns, 12)) if columns else P("Add {0} rows to {1}", count, table)
                steps.add("Action", words, (first, sql.before()))
                reading.section(f"INSERT INTO {table}", first, sql.before(), steps, words)
                continue
            sql.i = start
        sql.statement(steps)
        first, last = t.line, max(t.line, sql.before())
        if sql.made_routine and not steps.rows:
            hand_in()
            continue
        word = t.up if t.kind == "word" else t.text
        about = steps.rows and steps.rows[0]["body"] or ""
        name = sql.title or f"{word} {next(iter(sql.changes or sql.reads), '')}".strip()
        said = reading.said.get(about)
        words = again(said) if said else about
        if len(steps.rows) == 1 and not (word == "CREATE" and sql.title):
            small.append((name, first, last, steps.rows, words))
            if len(small) >= 150:
                hand_in()
            continue
        hand_in()
        if not sql.obvious:
            sql.summary(steps, first)
        record = reading.section(name, first, last, steps, words)
        sql.collect(record)
    hand_in()
    words = sorted({w.lower() for w in RESERVED | BEGINNINGS | {"TABLE", "VIEW", "INDEX", "FUNCTION", "PROCEDURE", "TRIGGER", "PRIMARY", "KEY", "FOREIGN", "REFERENCES", "NOT", "NULL", "DEFAULT", "UNIQUE", "CHECK", "CONSTRAINT", "RETURNS", "LANGUAGE", "REPLACE"}} - {"start", "go", "options", "ignore", "force"})
    return dict(words=words, anycase=True)


def again(tree):
    """The phrase a remembered text was built from."""
    return P(tree[0], *(again(p) if isinstance(p, list) else p for p in tree[1:]))
