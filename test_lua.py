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
"""Lua: the tests every language passes, and what is special in Lua."""
import unittest

import analyze_code, filetypes, test_sentences
from language_checks import checks

Common = checks(
    "lua", "lua",
    expected={
        "Top-level code": ["Tells the system which program runs this file", "Use the module json", "Set log_file (it never changes) to \"sales.log\"",
                           "Let objects based on Shop look up what they do not have in Shop", "Set prices to the list \"green\", \"black\" and \"mint\""],
        "Shop.new": ["Set shop to a new Shop holding a group with name set to name, stock set to an empty group and sold set to 0"],
        "Shop.add": ["If tea is not set or tea equals \"\"", "Stop Shop.add and raise \"a tea needs a name\""],
        "Shop.sell": ["Otherwise, if entry’s count is less than wanted", "Return false and \"not in stock\""],
        "Shop.report": ["For each key tea of this object’s stock, with its value entry", "Add tea to the end of names",
                        "Sort names, using (a small function: given a and b, it gives whether a is less than b) to compare"],
        "save": ["Set file to the file log_file, opened with the mode \"a\", stopping the program if it is missing. It is closed at the end of this block"],
        "load_orders": ["Set ok and orders to the outcome of calling json’s decode with path, catching any error", "If ok is not set or orders is not a table"],
        "main": ["For each tea in prices, in order, with its position i", "Skip to the next loop round", "Do the following, then repeat until tries equals 0",
                 "Print \"Sold %d orders for %.2f\" filled in with total and the result of calling round with shop’s sold"],
    },
    links=("main", "Shop.add"),
    good="local function f%d(a)\n  return a + %d\nend\n",
    bad="function ( {{ ;\n",
    deep=("x = ", "(", "1", ")", "", "if a then\n"),
    once=r"^#!.*$",
    shapes=test_sentences.CALLS + test_sentences.SUMS + test_sentences.PARTS + test_sentences.WORDS + [
        (2, 20, [20, 0], "{}:m({})"), (2, 7, [8, 8], "{} ~= {}"), (2, 9, [10, 9], "{} .. {}"), (1, 14, [14], "not {}"),
        (1, 14, [14], "#{}"), (2, 19, [0, 0], "{{{}, {}}}"), (2, 19, [0, 0], "{{u = {}, v = {}}}"), (2, 19, [0, 0], "{{[{}] = {}}}"), (1, 20, [0], "f{{{}}}"),
        (1, 1, [1], "function(q) return {} end"), (1, 20, [0], "tostring({})"), (1, 20, [0], "math.floor({})"), (2, 20, [0, 0], "math.max({}, {})"),
        (2, 20, [0, 0], "string.sub({}, {})"), (2, 20, [20, 0], "{}[#{}]"), (1, 20, [0], "type({})"), (2, 20, [0, 0], "f({{{}}}, {})")],
    around=("", "x = {}", ""),
)


def said(code):
    """The sentences for some code, without the step that defines nothing but the file."""
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["lua"], "t")
    assert report["build"]["faults"] == [], report["build"]["faults"]
    return [x["body"] for f in report["functions"] for x in f["rows"]]


class Lua(unittest.TestCase):
    def check(self, code, *wanted):
        self.assertEqual(said(code), list(wanted), code)

    def test_a_yes_or_no_that_is_stored_says_whether(self):
        self.assertEqual(said('local x\nx = a and type(a) == "string"')[-1:], ["Set x to a if that is missing or false, otherwise whether a is a text"])

    def test_words_after_a_value_say_what_they_are_about(self):
        self.assertEqual(said("local x, y\nx = ~f(a, b)\ny = f(a, ~b)")[-2:],
                         ["Set x to (the result of calling f with a and b) with every bit flipped", "Set y to the result of calling f with a and b with every bit flipped"])

    def test_local_and_shared_names(self):
        self.check("x = 1\nx = 2", "Set x, which all code can see, to 1", "Set x to 2")
        self.check("local x\nx = 1", "Create x, empty for now", "Set x to 1")

    def test_several_values_at_once(self):
        self.check("local a, b\na, b = b, a", "Create a and b, empty for now", "Set a and b to b and a, all at once")
        self.check("local a, b, c = 1", "Set a to 1. Set b and c to nothing (nil)")
        self.check("local a, b = f()", "Set a and b to the result of calling f")

    def test_attributes(self):
        self.check("local n <const> = 3", "Set n (it never changes) to 3")
        self.check("local f <close> = g()", "Set f to the result of calling g. It is closed at the end of this block")

    def test_or_and(self):
        self.check("local x = a or 5", "Set x to a or, if that is missing or false, 5")
        self.check("local x = a and b", "Set x to a if that is missing or false, otherwise b")
        self.check("local x = ok and \"yes\" or \"no\"", "Set x to \"yes\" if ok is set, otherwise \"no\"")
        # b could be false or missing: then it is not a plain choice between two values.
        self.check("local x = ok and b or c", "Set x to b if ok is set and that value is neither missing nor false, otherwise c")
        self.check("local x = a == 1 and b == 2", "Set x to whether a equals 1 and b equals 2")
        self.check("if a and not b then end", "If a is set and b is not set", "Do nothing here")

    def test_how_a_call_is_made(self):
        self.check("obj:m(x)", "Call m on obj with x")
        self.check("obj.m(obj, x)", "Call obj.m with obj and x")
        self.check("f\"a\"", "Call f with \"a\"")
        self.check("local j = require \"json\"", "Use the module json, called j here")

    def test_tables(self):
        self.check("t[#t + 1] = x", "Add x to the end of t")
        self.check("t[#t] = x", "Set the last item of t to x")
        self.check("t[n + 1] = x", "Set the entry at (n plus 1) in t to x")
        self.check("local n = #t", "Set n to the number of items in t")
        self.check("local t = { f() }", "Set t to a list of all the values from the result of calling f")

    def test_text(self):
        self.check("local s = a .. \"-\" .. b", "Set s to the text a then \"-\" then b")
        self.check("local s = (\"%d items\"):format(n)", "Set s to \"%d items\" filled in with n")
        self.check("local s = [==[a]]b]==]", "Set s to \"a]]b\"")
        self.check("local s = name:sub(1, 3)", "Set s to the first 3 characters of name")
        self.check("local s = name:sub(-2)", "Set s to the last 2 characters of name")
        self.check("if s:match(\"^%d+$\") then end", "If s matches the pattern \"^%d+$\"", "Do nothing here")
        self.check("local k, v = line:match(\"^(%w+)=(.*)$\")", "Set k and v to what the pattern \"^(%w+)=(.*)$\" picks out of line")
        # "find" on something that may be anything is only a call.
        self.check("local x = repo:find(name)", "Set x to the result of calling find on repo with name")

    def test_order_of_working_out(self):
        self.check("local r = -y ^ 2", "Set r to negative (y to the power of 2)")
        self.check("local r = (-y) ^ 2", "Set r to (negative y) to the power of 2")
        self.check("local r = not a == b", "Set r to whether (a is not set) equals b")

    def test_one_name_takes_one_of_the_further_values(self):
        self.check("local a = select(2, ...)", "Set a to value number 2 among the values this file was loaded with")

    def test_lua_55_global(self):
        self.check("global x, y", "Declare x and y, which all code can see")
        self.check("global x <const>", "Declare x, which all code can see and which may not be changed here")
        self.check("global <const> print", "Declare print, which all code can see and which may not be changed here")
        self.check("global <const> *", "From here on, any global name may be read, but none may be changed")
        self.check("global *", "From here on, any global name may be read and changed")
        self.check("global none", "From here on, no global name may be used unless it is declared")
        self.check("global x = 1", "Set x, which all code can see, to 1")
        self.check("global x\nx = 1", "Declare x, which all code can see", "Set x to 1")
        self.check("global function f() end", "Define the function f, which all code can see")

    def test_global_as_an_ordinary_name(self):
        self.check("global = 1", "Set global, which all code can see, to 1")
        self.check("global.x = 2", "Set global’s x to 2")
        self.check("local global\nglobal()", "Create global, empty for now", "Call global")
        self.check("local q = global\nw()", "Set q to global", "Call w")
        self.check("x = \"global y\" -- global z", "Set x, which all code can see, to \"global y\"")

    def test_named_further_values(self):
        for code in ("local function f(a, ...t) end", "local function f(... t) end"):
            self.assertIn("t holds any further values as a list, with their number in t.n", said(code), code)
        self.check("local h = function(...t) return t end", "Define the function h",
                   "t holds any further values as a list, with their number in t.n", "Return t")
        self.check("local n <const> = 1\nlocal <const> a, b = 1, 2", "Set n (it never changes) to 1",
                   "Set a and b to 1 and 2, all at once. The values marked const can never be changed")

    def test_nil_and_not(self):
        self.check("local r = x == nil", "Set r to whether x equals nothing (nil)")
        self.check("local r = x ~= nil", "Set r to whether x is not equal to nothing (nil)")
        self.check("local r = not x", "Set r to whether x is not set")
        self.check("local r = type(x) == \"nil\"", "Set r to whether x equals nothing (nil)")

    def test_more_words_after_what_is_called(self):
        self.check("require(\"awful.tag\").add(\"1\")", "Call add of (the module awful.tag, loaded when needed) with \"1\"")
        self.check("table.insert(t, require(\"m\"))", "Add (the module m, loaded when needed) to the end of t")
        self.check("a.b().c(1)", "Call c of (the result of calling a.b) with 1")

    def test_how_many_values(self):
        self.check("return (...)", "Hand this to the code that loads this file: the first of the values this file was loaded with")
        self.check("local m = ...", "Set m to the first of the values this file was loaded with")
        self.check("local t = { ... }", "Set t to a list of the values this file was loaded with")
        self.check("local a, b = ...", "Set a and b to the values this file was loaded with")
        self.check("local n, t = select(\"#\", ...)", "Set n to the number of values in the values this file was loaded with. Set t to nothing (nil)")

    def test_entries_without_a_name(self):
        rows = said("w {\n  {\n    a = 1,\n  },\n  b = 2,\n}")
        self.assertIn("Entry: a group with a set to 1", rows)

    def test_pattern_words(self):
        self.check("local a = s:match(p)", "Set a to the result of calling match on s with p")
        self.check("for a, b in s:gmatch(p) do end", "For each a and b in each match of the pattern p in s", "Do nothing here")
        self.check("local a = string.sub(s, 2, -2)", "Set a to the part of s that starts at position 2 and ends at position 2 counted from the end")

    def test_loops(self):
        self.check("for i = 10, 1, -2 do end", "For each i from 10 down to 1, in steps of 2", "Do nothing here")
        self.check("for _, v in ipairs(t) do end", "For each v in t, in order", "Do nothing here")
        self.check("for _, v in pairs(t) do end", "For each v in t", "Do nothing here")
        self.check("repeat n() until done", "Do the following, then repeat until done is set", "Call n")

    def test_goto(self):
        self.check("while a do goto continue ::continue:: end", "Repeat while a is set", "Skip to the next loop round", "The part below is called continue")
        self.check("::top:: goto top", "The part below is called top", "Continue at the part called top")

    def test_errors(self):
        self.check("error(\"no\", 2)", "Stop the program and raise \"no\". The error points at the caller")
        self.check("local ok = pcall(f, 1)", "Set ok to the outcome of calling f with 1, catching any error")
        self.check("assert(n > 0, \"low\")", "Stop with an error unless n is greater than 0. The error says \"low\"")

    def test_functions_in_tables_and_classes(self):
        report = analyze_code.analyze(b"local M = {}\nM.add = function(a) return a end\nfunction M:go() return self.n end\nM.__index = M\nreturn M\n",
                                      filetypes.LANGUAGES["lua"], "t")
        self.assertEqual([f["name"] for f in report["functions"]], ["Top-level code", "M.add", "M.go"])
        self.assertEqual([c["name"] for c in report["classes"]], ["M"])
        self.assertEqual(report["functions"][0]["rows"][-1]["body"], "Hand this to the code that loads this file: M")

    def test_description(self):
        report = analyze_code.analyze(b"--- Adds one.\n-- @param a a number\nlocal function f(a)\n  return a + 1\nend\n", filetypes.LANGUAGES["lua"], "t")
        self.assertEqual(report["functions"][-1]["summary"], "Adds one.")

    def test_not_explained(self):
        for code in ("local x = = 2", "if then else"):
            report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["lua"], "t")
            rows = [x for f in report["functions"] for x in f["rows"]]
            self.assertEqual(report["build"]["faults"], [], code)
            self.assertTrue(report["issues"] and any(x["tag"] == "Review" or "the code “" in x["body"] for x in rows) or report["issues"], code)
        # Luau's "+=" is not Lua: nothing may be made up for it.
        self.assertEqual(said("x += 1"), ["Not explained: “x += 1”"])
        self.assertEqual(said("if a != b then f() end"), ["Not explained: “if a != b then f() end”"])


if __name__ == "__main__":
    unittest.main()
