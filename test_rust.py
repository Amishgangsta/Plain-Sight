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
"""Rust: the everyday file, what is shared by every language, and what is special or easy to get wrong in Rust."""
import unittest

import analyze_code, filetypes
from language_checks import checks

EXPECTED = {
    "Definitions": ["Use HashMap from std::collections", "The fixed value TAX is 0.19", "Let the compiler write Debug and Clone for the definition below",
                    "Define the structure Item", "Each object has price (f64)", "The choices are Small and Large", "Add to the type Shop"],
    "Shop.new": ["Return a new Shop using owner set to owner as text and stock set to an empty lookup table"],
    "Shop.add": ["If item’s name is empty", "Return the error \"a name is needed\" as text", "Return success"],
    "Shop.price": ["Unless the result of calling get on this object’s stock with name has a value, called item from here on", "Set factor to the outcome of the case chosen below using size",
                   "Case Size::Large", "The outcome of this case is 1.5", "Return item’s price times factor times (1.0 plus TAX)"],
    "load": ["Set text to all text in the file path, handing any error on to the caller", "For each line in the lines of text", "If the length of parts is less than 2",
             "Skip to the next loop round", "If the result of calling add on shop with item failed, with the error called problem from here on"],
    "main": ["Set shop to the result of calling Shop::new with \"Randy\" (it may change later)", "Stop with an error unless price is at least 0.0. The error says \"a price below zero\""],
}
# Every kind of value: (number of parts, how tightly it holds together, how tightly each part must, the code).
# Some get brackets more often than Rust needs: the parser cannot read "a..[b, c]" or "a..&mut b".
SHAPES = [
    (1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})"), (1, 20, [0], "Thing({})"), (1, 20, [0], "Some({})"), (1, 20, [0], "Ok({})"), (1, 20, [0], "Err({})"),
    (2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 12, [12, 13], "{} * {}"), (2, 7, [8, 8], "{} > {}"), (2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"),
    (2, 20, [20, 0], "{}[{}]"), (2, 20, [20, 0], "{}.m({})"), (1, 20, [20], "{}.k"), (1, 20, [20], "{}.0"), (1, 14, [15], "-{}"), (1, 14, [15], "!{}"), (1, 14, [15], "*{}"),
    (1, 14, [15], "&{}"), (1, 14, [15], "&mut {}"), (1, 13, [14], "{} as u8"), (1, 20, [20], "{}?"), (1, 20, [20], "{}.await"), (1, 20, [20], "{}.unwrap()"),
    (2, 20, [20, 0], "{}.expect({})"), (2, 20, [20, 0], "{}.unwrap_or({})"), (1, 20, [20], "{}.clone()"), (1, 20, [20], "{}.len()"), (2, 20, [20, 0], "{}.map({})"),
    (1, 1, [1], "|q| {}"), (1, 1, [1], "move |q| {}"), (2, 2, [0, 0], "[{}, {}]"), (2, 2, [0, 0], "[{}; {}]"), (2, 20, [0, 0], "({}, {})"), (2, 20, [0, 0], "S {{ u: {}, v: {} }}"),
    (2, 2, [15, 15], "{}..{}"), (2, 2, [15, 15], "{}..={}"), (2, 20, [0, 0], "vec![{}, {}]"), (2, 20, [0, 0], "format!(\"{{}} {{:?}}\", {}, {})"), (1, 20, [0], "String::from({})"),
]


Common = checks("rust", "rs", expected=EXPECTED, links=("load", "Shop.add"), good="fn f%d(a: i32) -> i32 {\n    a + %d\n}\n", bad="fn ( {{ ;;\n",
                deep=("fn f() { let x = ", "(", "1", ")", "; }", "if a {\n"), shapes=SHAPES, around=("fn t() {", "x = {};", "}"))


def rows(code):
    """The sentences for the inside of a function, or of a whole file when it starts with something else."""
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["rust"], "t")
    assert not report["build"]["faults"], report["build"]["faults"]
    return [r["body"] for f in report["functions"] if not f["usr"].endswith(":top") for r in f["rows"]] or [r["body"] for f in report["functions"] for r in f["rows"]]


class Rust(unittest.TestCase):
    def say(self, code, *sentences):
        self.assertEqual(rows(code), list(sentences))

    def test_words_that_could_be_read_two_ways(self):
        self.say('fn t() {\n    x = format!("{}", a);\n    x = a[..=b];\n}', "Set x to a as text", "Set x to the part of a up to position b")
        self.say("fn t() {\n    x = a.split(b.ok_or(c));\n}", "Set x to a split at each (b, or the error c if it is missing)")
        self.say("fn t() {\n    x = dbg!(S { u: a });\n}", "Set x to (a new S using u set to a), also printed to help find faults")

    def test_a_yes_or_no_that_is_stored_says_whether(self):
        self.say("fn f() {\n    x = a.is_err();\n    y = [a.contains(b)];\n}", "Set x to whether a did not succeed", "Set y to the list whether a contains b")

    def test_the_last_value_is_given_back(self):
        self.say("fn f(a: u8) -> u8 { a + 1 }", "Return a plus 1")
        self.say("fn f(a: u8) { g(a) }", "Call g with a")
        self.say("fn f(a: u8) -> u8 { if a > 1 { a } else { 0 } }", "If a is greater than 1", "Return a", "Otherwise", "Return 0")

    def test_choices_as_values(self):
        self.say("fn f() { let x = if a { 1 } else { 2 }; }", "Set x to 1 if a is true, otherwise 2")
        self.say("fn f() { let x = match a { 1..=5 => 2, _ => 3 }; }", "Set x to the outcome of the case chosen below using a", "Case the numbers from 1 to 5",
                 "The outcome of this case is 2", "If no case matches", "The outcome of this case is 3")

    def test_patterns(self):
        self.say("fn f() { if let Some(x) = y { } }", "If y has a value, called x from here on", "Do nothing here")
        self.say("fn f() { let Ok(x) = y else { return; }; }", "Unless y succeeded, with the result called x from here on", "Leave this function")
        self.say("fn f() { match a { E::A { x, .. } if x > 0 => {} _ => {} } }", "Choose a case using a", "Case E::A with x, if x is greater than 0", "Do nothing here",
                 "If no case matches", "Do nothing here")
        self.say("fn f() { let (a, _) = p; }", "Set the parts a and a part that is not kept to p")

    def test_parts_thrown_away_and_parts_matched(self):
        self.say("fn f() { (x, _) = p(); }", "Set a group with x and a part that is not kept to the result of calling p")
        self.say("fn f() { _ = p(); }", "Call p, ignoring the outcome")
        self.say("fn f() { let S(x, _) = p; }", "Set (the parts S, holding x and a part that is not kept) to p")
        self.say("fn f() { match t { (1, _) => {} _ => {} } }", "Choose a case using t", "Case a group with 1 and anything", "Do nothing here",
                 "If no case matches", "Do nothing here")

    def test_a_pattern_with_a_name(self):
        for pattern, words in {"x @ 1..=5": "the numbers from 1 to 5 (called x here)", "x @ E::A(_)": "(E::A, holding anything) (called x here)", "Some(0)": "Some, holding 0", "x @ Some(0)": "(Some, holding 0) (called x here)", "Some((a, _))": "Some, holding a group with anything (called a) and anything",
                               "Some(_)": "any value", "Some(x)": "a value (called x)", "x @ [_, ..]": "all of a list with anything and any further values (called x here)",
                               "[x @ ..]": "a list with any further values (called x here)", "[a, x @ ..]": "a list with anything (called a) and any further values (called x here)", "[x]": "a list of just anything (called x)",
                               "[..]": "a list with any further values"}.items():
            self.say("fn f() { match t { " + pattern + " => {} _ => {} } }", "Choose a case using t", "Case " + words, "Do nothing here", "If no case matches", "Do nothing here")

    def test_types_behind_a_call_do_not_show_the_code(self):
        self.say("fn f() { let d = v.iter().map(g).sum::<usize>(); }", "Set d to the total of v with each item changed by g")
        self.say("fn f() { let d = v.iter().sum::<u8>(); }", "Set d to the total of v")
        self.say("fn f() { let d = None::<&str>; }", "Set d to nothing (None)")

    def test_lending_what_a_value_holds(self):
        self.say("fn f() { g(&*v, &**v, &mut **v, **v); }",
                 "Call g with (what v points to, lent), (what v points to, lent), (what v points to, lent to be changed) and what what v points to points to")

    def test_stand_in_values(self):
        self.say("fn f() { let a = g().unwrap_or(0); }", "Set a to (the result of calling g) or, if there is no value, 0")
        self.say("fn f() { let a = b.unwrap_or_default(); }", "Set a to b or, if there is no value, the empty value")
        self.say("fn f() { let a = b.unwrap_or_else(g); }", "Set a to b or, if there is no value, what g gives")

    def test_errors(self):
        self.say("fn f() -> Result<(), E> { save()?; }", "Call save, handing any error on to the caller")
        self.say("fn f() { save().unwrap(); }", "Call save, stopping the program if that fails")
        self.say("fn f() { let a = b.parse::<u8>().expect(\"no number\"); }", "Set a to b read as u8, stopping the program with the message \"no number\" if that fails")

    def test_question_mark_says_what_the_function_gives_back(self):
        self.say("fn f() -> Option<u8> { g()?; }", "Call g, leaving the function with nothing if it is missing")
        self.say("fn f() -> io::Result<()> { g()?; }", "Call g, handing any error on to the caller")
        self.say("fn f() -> Outcome { g()?; }", "Call g, leaving at once with the error or nothing if there is no value")
        self.say("fn f() -> Option<u8> { let c = |a| -> Result<u8, E> { let b = g(a)?; h(b) }; }", "Set c to a function given a, shown below",
                 "The function given a", "Set b to the result of calling g with a, handing any error on to the caller", "Return the result of calling h with b")

    def test_exclamation_mark(self):
        self.say("fn f(a: bool) { x = !a; }", "Set x to whether a is not true")
        self.say("fn f(a: u32) { x = !a; }", "Set x to a with every bit flipped")
        self.say("fn f() { x = !a; }", "Set x to the opposite of a")
        self.say("fn f(a: T) { x = !a.is_full(); }", "Set x to whether the result of calling is_full on a is not true")
        self.say("fn f(a: u32) { let a = g(); x = !a; }", "Set a to the result of calling g", "Set x to the opposite of a")
        self.say("fn f() { while !a { } }", "Repeat while a is not true", "Do nothing here")
        self.say("fn f(mask: u8) { x = a & !mask; }", "Set x to the bits set in both a and (mask with every bit flipped)")

    def test_brackets_keep_apart_what_belongs_together(self):
        self.say("fn f() { c.send(vec![\"a\".into()])?; }",
                 "(Call send on c with a list that can grow, with \"a\" converted to the type needed here), leaving at once with the error or nothing if there is no value")

    def test_values_that_only_some_builds_have(self):
        self.say("fn f() { g(a, #[cfg(unix)] b); }", "Call g with the values listed below", "Entry: a", "Only when the program is built with unix: what follows", "Entry: b")
        self.say("fn f() { let s = S { #[cfg(unix)] a: 1, ..d() }; }", "Set s to a new S using the values listed below", "Only when the program is built with unix: what follows",
                 "a set to 1", "The rest is taken from the result of calling d")

    def test_a_long_new_object_says_where_the_rest_comes_from(self):
        self.say("fn f() { let s = S {\n a: 1,\n b: 2,\n c: 3,\n d: 4,\n e,\n ..d()\n }; }", "Set s to a new S using the values listed below",
                 "a set to 1", "b set to 2", "c set to 3", "d set to 4", "e set to e", "The rest is taken from the result of calling d")

    def test_macros_that_stand_for_a_value(self):
        self.say("fn f() { g(file!()); }", "Call g with what the macro file gives")
        self.say("fn f() { if cfg!(windows) { } }", "If the program is built with windows", "Do nothing here")
        self.say("fn f() { x = cfg!(not(unix)); }", "Set x to whether the program is built without unix")
        self.say("fn f() { x = matches!(a, 1); }", "Set x to whether a fits the pattern 1")

    def test_the_message_of_a_stop_is_kept(self):
        self.say("fn f() { unreachable!(\"bad {x}\") }", "Stop the program: this point should never be reached. The error says \"bad \" then x")
        self.say("fn f() { todo!() }", "Stop the program: this part is not written yet")

    def test_select(self):
        self.say("async fn f() { loop { tokio::select! { Some(m) = rx.recv(), if !done => { g(m); } _ = stop => break, else => return, } } }",
                 "Repeat forever", "Wait until one of these can happen, then do it",
                 "Only considered if done is not true: Once this is done: Call recv on rx, if the result fits the pattern a value (called m)", "Call g with m",
                 "Once stop has finished", "Leave the loop", "If none of these can happen", "Leave this function")
        self.say("fn f() { select! { a => b } }", "Not explained: “select! { a => b }”")

    def test_borrowing_and_casting(self):
        self.say("fn f() { g(&a, &mut b, *c, d as u64); }", "Call g with (a, lent), (b, lent to be changed), what c points to and (d converted to u64)")

    def test_text_with_values(self):
        self.say("fn f() { println!(\"{} of {total:?}, {{ok}}\", done); }", "Print the text done then \" of \" then total shown in detail then \", {ok}\"")
        self.say("fn f() { println!(\"{}\", total(a)); }", "Print the result of calling total with a")

    def test_series(self):
        self.say("fn f() { let n = v.iter().filter(|x| x.ok).count(); }", "Set n to the number of items in the items of v that pass a small function: given x, it gives x’s ok")
        self.say("fn f() { let n = v.map(|x| x.ok); }", "Set n to v with its content changed by a small function: given x, it gives x’s ok")

    def test_a_small_function_that_only_does(self):
        self.say("fn f() { v.for_each(|x| println!(\"{x}\")); }", "For each item of v, run a small function: given x, it does this: print x")

    def test_loops(self):
        self.say("fn f() { 'a: loop { break 'a; } }", "The part below is called 'a", "Repeat forever", "Leave the 'a loop")
        self.say("fn f() { for _ in 0..3 { } }", "Once for each of the numbers from 0 to just before 3", "Do nothing here")

    def test_conditions_of_the_build_are_kept(self):
        self.say("fn f() { let v = [\n#[cfg(unix)]\n1,\n2,\n]; }", "Set v to a list of 2 entries, listed below", "Only when the program is built with unix: what follows", "Entry: 1", "Entry: 2")
        self.say("#[cfg(not(test))]\nfn f() {}", "Only when the program is built without testing: what follows", "Define the function f")

    def test_classes_and_links(self):
        report = analyze_code.analyze(b"struct S { n: u8 }\nimpl S { fn a(&self) -> u8 { self.n } fn b(&self) { self.a(); } }\nfn main() { let s = S { n: 1 }; s.b(); }\n", filetypes.LANGUAGES["rust"], "t")
        self.assertEqual([(c["name"], [f["name"] for f in c["fields"]]) for c in report["classes"]], [("S", ["n"])])
        found = {f["name"]: f for f in report["functions"]}
        self.assertEqual([c["wanted"] for c in found["S.b"]["calls"]], [["S.a"]])
        self.assertEqual([c["wanted"] for c in found["main"]["calls"]], [["S.b"]])
        self.assertTrue(found["main"].get("start"))
        self.assertEqual(found["S.a"]["fieldRefs"], ["rust:t:S.n"])

    def test_what_is_not_understood_is_said_so(self):
        self.say("macro_rules! m {\n    ($a:expr) => { $a + 1 };\n}\n", "Define the macro m", "Not explained: “($a:expr) => { $a + 1 }”")
        self.say("fn f() {\n    other! {\n        a = b => c,\n        d = e => f,\n    }\n}", "Not explained: “other! { a = b => c, d = e => f, }”")
        report = analyze_code.analyze(b"fn f() {\n    other! {\n        a = b => c,\n        d = e => f,\n    }\n}\n", filetypes.LANGUAGES["rust"], "t")
        self.assertLess(*report["build"]["explained"])


if __name__ == "__main__":
    unittest.main()
