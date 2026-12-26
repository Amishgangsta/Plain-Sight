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
"""Go: the everyday file, unusual files, and what is special about the language."""
import unittest

import analyze_code, filetypes
from language_checks import checks
from test_sentences import CALLS, SUMS, PARTS, SIGNS

Common = checks(
    "go", "go",
    expected={
        "Definitions": ["The code below belongs to main", "Use the module strings", "The fixed value Large is 2", "Define the structure Shop",
                        "Each object includes a sync.Mutex, whose parts it can use directly", "Each object has stock (a group storing int under string)",
                        "Define what a type must offer to count as Describer", "Define the function Shop.Add"],
        "Shop.Add": ["If count is at most 0", "Lock this object, waiting until it is free", "When this function ends, however it ends: unlock this object",
                     "Add count to the entry at name in this object’s stock"],
        "Shop.Describe": ["Choose a case using size", "Case Small", "If no case matches"],
        "Shop.Load": ["Set data to all text in the file path, and err to any error", "If there is an error (err)",
                      "Return the values 0 and an error saying the text \"read \" then path then \": \" then err", "For each line in lines", "If there is no error (err)"],
        "Shop.Missing": ["For each key name and its value count in this object’s stock", "Add name to the end of gone"],
        "main": ["Set double to a small function: given n, it gives n times 2", "Set price to the entry at \"tea\" in shop’s stock, and ok to whether it was there"],
    },
    links=("main", "Shop.Add"),
    good="func f%d(a int) int {\n\treturn a + %d\n}\n",
    bad="func ( {{ ;\n",
    deep=("package a\nvar a = ", "(", "1", ")", "", "func f() {\n"),
    shapes=CALLS + SUMS + PARTS + SIGNS[:2] + [
        (1, 14, [14], "!{}"), (1, 14, [14], "&{}"), (1, 14, [14], "*{}"), (1, 14, [14], "<-{}"), (1, 20, [0], "len({})"), (1, 20, [0], "string({})"),
        (1, 20, [0], "[]byte({})"), (2, 20, [0, 0], "append({}, {})"), (2, 20, [20, 0], "strings.Split({}, {})"), (1, 20, [20], "{}.(T)"), (2, 20, [20, 0], "{}[{}:]"),
        (2, 20, [20, 0], "{}[:{}]"), (2, 20, [0, 0], "[]int{{{}, {}}}"), (2, 20, [0, 0], "T{{u: {}, v: {}}}"), (1, 1, [1], "func() int {{ return {} }}"),
        (2, 10, [10, 11], "{} &^ {}"), (1, 20, [0], "make([]int, {})"), (2, 20, [0, 0], "max({}, {})")],
    around=("package a; import \"strings\"; func t() {", "x = {}", "}"),
)


def rows(code):
    report = analyze_code.analyze(("package a\n" + code).encode(), filetypes.LANGUAGES["go"], "t")
    return [r["body"] for f in report["functions"] for r in f["rows"]][1:]


def inside(code, imports=""):
    """The sentences for statements inside a function."""
    return rows(f"{imports}\nfunc f() {{\n{code}\n}}\n")[2 if imports else 1:]


class Special(unittest.TestCase):
    def test_several_results_and_the_blank(self):
        self.assertEqual(inside("a, err := g()"), ["Set a to the result of calling g, and err to any error"])
        self.assertEqual(inside("a, _ := g()"), ["Set a to the first value given back by the result of calling g"])
        self.assertEqual(inside("_, b := g()"), ["Set b to the second value given back by the result of calling g"])
        self.assertEqual(inside("a, b, c := g()"), ["Set a, b and c to the parts of the result of calling g"])

    def test_swapping_reads_the_old_values(self):
        self.assertEqual(inside("a, b = b, a"), ["At once, using the old values: Set a to b. Set b to a"])
        self.assertEqual(inside("a, b = 1, 2"), ["Set a to 1. Set b to 2"])

    def test_comma_ok(self):
        self.assertEqual(inside("v, ok := m[k]"), ["Set v to the entry at k in m, and ok to whether it was there"])
        self.assertEqual(inside("v, ok := x.(int)"), ["Set v to x treated as int, and ok to whether that worked"])
        self.assertEqual(inside("if v, ok := m[k]; ok {\n}")[:2], ["Set v to the entry at k in m, and ok to whether it was there", "If ok is true"])

    def test_errors_and_nil(self):
        self.assertEqual(inside("if err != nil {\n}")[0], "If there is an error (err)")
        self.assertEqual(inside("if p != nil {\n}")[0], "If p is set")
        self.assertEqual(inside("x = err == nil"), ["Set x to whether there is no error (err)"])

    def test_switch_does_not_go_on_by_itself(self):
        said = inside("switch x {\ncase 1:\n\ta()\ncase 2, 3:\n\tfallthrough\ndefault:\n}")
        self.assertEqual(said, ["Choose a case using x", "Case 1", "Call a", "Case 2 or 3", "Go on into the next case", "If no case matches"])

    def test_loops(self):
        self.assertEqual(inside("for {\n}")[0], "Repeat forever")
        self.assertEqual(inside("for i := range 5 {\n}")[0], "For each i in the numbers from 0 to just before 5")
        self.assertEqual(inside("for k := range map[string]int{} {\n}")[0], "For each key k of an empty group")
        self.assertEqual(inside("for i := range things {\n}")[0], "Go through things, with i set to each position, key or item in turn")
        self.assertEqual(inside("for _, v := range things {\n}")[0], "For each v in things")

    def test_defer_go_and_channels(self):
        self.assertEqual(inside("defer f.Close()"), ["When this function ends, however it ends: close f"])
        self.assertEqual(inside("go work(1)"), ["Start this at the same time, without waiting for it: call work with 1"])
        self.assertEqual(inside("ch <- 1\nv := <-ch\n<-done\nclose(ch)"), ["Send 1 into ch", "Set v to the next value received from ch", "Wait for a value from done", "Close ch"])

    def test_iota(self):
        self.assertEqual(rows("const (\n\tA = 1 << iota\n\tB\n\t_\n\tD\n)"), ["The fixed value A is 1", "The fixed value B is 2", "One value is skipped here", "The fixed value D is 8"])

    def test_lists_and_maps(self):
        self.assertEqual(inside("a = append(a, 1)\na = append(a, b...)\nc = append(a, 1)"), ["Add 1 to the end of a", "Add everything in b to the end of a", "Set c to a followed by 1"])
        self.assertEqual(inside("x := make([]int, 0, 8)\ny := make([]int, 8)"), ["Set x to an empty list of int with room for 8", "Set y to a new list of 8 empty values (int)"])
        self.assertEqual(inside("x := make([]*a.T, 0, n)\ny := make([]*T, n)"), ["Set x to an empty list of addresses of a.T with room for n", "Set y to a new list of n empty values (addresses of T)"])
        self.assertEqual(inside("delete(m, k)"), ["Remove k from m"])

    def test_methods_speak_of_this_object(self):
        self.assertIn("Set this object’s n to 1", rows("type T struct{ n int }\nfunc (t *T) Set() {\n\tt.n = 1\n}"))

    def test_a_package_name_is_not_a_known_call_without_its_import(self):
        self.assertEqual(inside("x := strings.ToUpper(a)", 'import "strings"'), ["Set x to a in capitals"])
        self.assertEqual(inside("x := strings.ToUpper(a)"), ["Set x to the result of calling ToUpper on strings with a"])

    def test_build_lines(self):
        self.assertIn("Only build this file when this holds: “linux && !cgo”", analyze_said("//go:build linux && !cgo\n\npackage a\n"))

    def test_what_is_not_explained(self):
        for code in ("x := foo(1 2)", "x := iota"):
            report = analyze_code.analyze(f"package a\nfunc f() {{\n\t{code}\n}}\n".encode(), filetypes.LANGUAGES["go"], "t")
            self.assertLess(*report["build"]["explained"], code)
            self.assertEqual(report["build"]["faults"], [])

    def test_new_with_a_value(self):
        """Go 1.26: new(value). The parser only knows new(Type), so it must not be left to make something of the pieces."""
        self.assertEqual(inside('x := new("label-1")'), ["Set x to the address of a new copy of \"label-1\""])
        self.assertEqual(inside("x := new(5)\ny := new(f(1))"), ["Set x to the address of a new copy of 5", "Set y to the address of a new copy of the result of calling f with 1"])
        self.assertEqual(inside('t := &T{A: new("a)b"), B: 2}'), ["Set t to the address of a new T using A set to the address of a new copy of \"a)b\" and B set to 2"])
        self.assertEqual(inside("x := new(int)\ny := new([]int)\nz := new(sync.WaitGroup)"),
                         ["Set x to the address of a new empty int", "Set y to the address of a new empty place for a list of int", "Set z to the address of a new sync.WaitGroup"])
        self.assertEqual(inside("n := 1\nx := new(n)\ny := new(names[n])")[1:], ["Set x to the address of a new copy of n", "Set y to the address of a new copy of the entry at n in names"])

    def test_new_of_a_name_from_somewhere_else(self):
        """Nothing shows whether it is a type or a value: the words are true for both."""
        self.assertEqual(inside("x := new(elsewhere)\ny := new(other.Name)"),
                         ["Set x to the address of a new elsewhere", "Set y to the address of a new other.Name"])
        self.assertEqual(rows("type T int\nfunc g[E any]() {\n\tx := new(T)\n\ty := new(E)\n}")[-2:],
                         ["Set x to the address of a new empty T", "Set y to the address of a new empty E"])

    def test_a_function_taken_from_a_list_is_called_not_converted_to(self):
        self.assertEqual(inside("a := 1\nhandler = o.middlewares[a](handler)")[1:], ["Set handler to the result of calling the entry at a in o’s middlewares with handler"])
        self.assertEqual(inside("x = pkg.Things[k](h)"), ["Set x to the result of applying pkg.Things[k] to h"])
        self.assertEqual(rows("type Set[K any] []K\nfunc g(o []int) {\n\tb := Set[int](o)\n}")[-1], "Set b to o converted to Set[int]")

    def test_a_key_that_is_worked_out_is_said_in_words(self):
        self.assertEqual(inside('h = model.LabelSet{model.LabelName(tc.label): "v"}'),
                         ['Set h to a new model.LabelSet using the result of calling LabelName on model with tc’s label: "v"'])

    def test_a_server_without_a_handler_of_its_own(self):
        self.assertEqual(inside("http.ListenAndServe(addr, nil)", 'import "net/http"'), ["Answer web requests on addr using the handlers registered earlier"])

    def test_panic_in_everyday_words(self):
        self.assertEqual(inside('panic("no")'), ['Stop the program with the error "no", unless it is caught'])

    def test_words_after_a_value_say_what_they_are_about(self):
        self.assertEqual(inside("x = ^a[:b]\ny = a[:^b]"),
                         ["Set x to (the part of a before position b) with every bit flipped", "Set y to the part of a before position b with every bit flipped"])
        self.assertEqual(inside("x = [][]int{0: []int{a}, 1: b}\ny = [][]int{[]int{0: a, 1: b}}"),
                         ["Set x to the list (the list a) at position 0 and b at position 1", "Set y to the list (the list a at position 0 and b at position 1)"])

    def test_nothing_is_said_from_broken_pieces(self):
        for code in ("y := foo(1 2)", 'z := []string{"a" "b"}', "if x == = 1 {\n}"):
            said = inside(code)
            self.assertTrue(all(s.startswith("Not explained") for s in said), said)

    def test_pointers_in_a_list(self):
        self.assertEqual(inside("x := []*dto.Bucket{{A: 1}}"), ["Set x to the list the address of a new dto.Bucket using A set to 1"])
        self.assertEqual(rows("var x *[]byte"), ["Declare x as the address of a list of byte"])

    def test_a_remainder_shows_what_is_divided(self):
        self.assertEqual(inside("x = a - (b+c)%d\ny = a%b + c"),
                         ["Set x to a minus ((b plus c) remainder after dividing by d)", "Set y to (a remainder after dividing by b) plus c"])

    def test_several_constants_on_one_line(self):
        self.assertEqual(inside("const a, b uint8 = 0, 1 << 1"), ["The fixed value a is 0. The fixed value b is 1 with its bits moved left by 1"])

    def test_what_cannot_be_read_is_reported(self):
        report = analyze_code.analyze(b"package a\nfunc f() {\n\tx := = 2\n}\n", filetypes.LANGUAGES["go"], "t")
        self.assertEqual(report["issues"], ["Line 3: this part could not be read as Go."])

    def test_iota_outside_a_constant_is_not_guessed(self):
        self.assertIn("the code “iota”", inside("x = iota")[0])


def analyze_said(text):
    report = analyze_code.analyze(text.encode(), filetypes.LANGUAGES["go"], "t")
    return [r["body"] for f in report["functions"] for r in f["rows"]]


if __name__ == "__main__":
    unittest.main()
