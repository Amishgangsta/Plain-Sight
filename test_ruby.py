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
"""Ruby: the tests every language passes, and what is special in Ruby."""
import unittest

import analyze_code, filetypes, test_sentences
from language_checks import checks

Common = checks(
    "ruby", "rb",
    expected={
        "Top-level code": ["Tells the system which program runs this file", "Use the module \"json\"", "Bring in the module \"printer\", kept in another file",
                           "Set TAX_RATE to 0.19", "Define the module Shop", "Define the class Tea", "Let other code read name and price", "If this file is started directly"],
        "Shop.Tea.initialize": ["Set this object’s name to name"],
        "Shop.Tea.available?": ["Return whether this object’s count is greater than 0"],
        "Shop.Store.sell": ["If tea is not set", "Return false", "Otherwise, if wanted is greater than 10", "Subtract wanted from tea’s count", "Return true"],
        "Shop.Store.label": ["Choose a case using size", "Case the numbers from 1 to 5", "Return \"few\"", "If no case matches"],
        "Shop.Store.save": ["If the preceding steps raise IOError (called e), handle it here", "Whatever happened above, finish with these steps"],
        "main": ["Set store to a new Shop::Store", "For each color in COLORS, in order, with its position i", "Skip to the next loop round", "Leave the loop",
                 "Repeat while attempts is greater than 0"],
    },
    links=("main", "Shop.Store.add"),
    good="def f%d(a)\n  a + %d\nend\n",
    bad="def ( {{ ;\n",
    deep=("x = ", "(", "1", ")", "", "if a\n"),
    once=r"^(?:#!.*|__END__)$",
    shapes=test_sentences.CALLS + test_sentences.SUMS + test_sentences.PARTS + test_sentences.SIGNS + [  # "and", "or" bind alike in Ruby: tested below
        (1, 14, [14], "!{}"), (2, 20, [20, 0], "{}.m({})"), (1, 20, [20], "{}.k"), (2, 20, [0, 0], "[{}, {}]"),
        (2, 20, [0, 0], "{{u: {}, v: {}}}"), (2, 20, [20, 0], "{}.map {{ |q| {} }}"), (1, 1, [1], "->(q) {{ {} }}"), (1, 20, [20], "{}.length"),
        (1, 20, [20], "{}.abs"), (2, 20, [20, 0], "{}.split({})"), (2, 7, [8, 8], "{} == {}"), (2, 2.5, [2.6, 2.6], "{}..{}"), (1, 20, [0], "Thing.new({})")],
    around=("def t", "  x = ({})", "end"),  # brackets: "x = a and b" alone means "(x = a) and b"
)


def said(code):
    """The sentences for some code."""
    report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["ruby"], "t")
    assert report["build"]["faults"] == [], report["build"]["faults"]
    return [x["body"] for f in report["functions"] for x in f["rows"]]


class Ruby(unittest.TestCase):
    def check(self, code, *wanted):
        self.assertEqual(said(code), list(wanted), code)

    def test_a_name_alone_is_a_value_or_a_call(self):
        self.check("x = total\ny = x", "Set x to the result of calling total", "Set y to x")

    def test_the_last_value_is_given_back(self):
        self.check("def m(a)\n  a + 1\nend", "Define the function m", "Return a plus 1")
        self.check("def m(a)\n  @x ||= a\nend", "Define the function m", "If this object’s x is not set, set it to a", "Return this object’s x")
        self.check("def m\n  puts 1\nend", "Define the function m", "Print 1")
        self.check("def x=(a)\n  @x = a\nend", "Define the function x=", "Set this object’s x to a")

    def test_and_or(self):
        self.check("x = 1\ny = 2\nz = x || y", "Set x to 1", "Set y to 2", "Set z to x or, if that is missing or false, y")
        self.check("def m(a)\n  a or return\n  1\nend", "Define the function m", "If a is not set", "Leave this function", "Return 1")
        self.check("a = b = c = 1\nx = a || b && c", "Set a, b and c to 1", "Set x to a or, if that is missing or false, (b if that is missing or false, otherwise c)")

    def test_the_words_and_or_bind_alike(self):
        self.check("a = b = c = 1\nif a or b and c then end", "Set a, b and c to 1", "If (a is set or b is set) and c is set", "Do nothing here")
        self.check("a = b = c = 1\nif a || b && c then end", "Set a, b and c to 1", "If a is set or (b is set and c is set)", "Do nothing here")

    def test_modifiers(self):
        self.check("a = 1\na += 1 while a < 3", "Set a to 1", "Repeat while a is less than 3", "Add 1 to a")
        self.check("a = 1\na = 2 unless a", "Set a to 1", "If a is not set", "Set a to 2")
        self.check("a = 0\nbegin\n  a += 1\nend until a > 3", "Set a to 0", "Do the following, then repeat until a is greater than 3", "Add 1 to a")

    def test_missing_values(self):
        self.check("a = 1\nputs 2 if a.nil?\nputs 3 unless a.nil?", "Set a to 1", "If a is nothing (nil)", "Print 2", "If a is not nothing (nil)", "Print 3")

    def test_blocks(self):
        self.check("a = [1]\nb = a.map(&:to_s)", "Set a to the list 1", "Set b to a new list made from a by a small function that calls to_s on what it is given")
        self.check("a = [1]\na.each { |x| puts x }", "Set a to the list 1", "For each x in a", "Print x")
        self.check("3.times { |i| puts i }", "Repeat 3 times, counting with i from 0", "Print i")

    def test_next_and_break_inside_a_block(self):
        self.check("a = []\na.map do |x|\n  next 0\nend", "Set a to an empty list", "Work out a new list made from a by a function given x, shown below",
                   "The function given x", "Give back 0 from the function handed to map")

    def test_add_to(self):
        self.check("def m(list)\n  list << 1\nend", "Define the function m", "Add 1 to the end of list", "Return list")

    def test_a_value_with_a_second_choice_keeps_to_itself(self):
        self.check("h = {}\ny = h.fetch(:a, 1) + 2\nz = h.fetch(:a, 1 + 2)", "Set h to an empty group",
                   "Set y to (the value stored under :a in h or, if that is missing, 1) plus 2", "Set z to the value stored under :a in h or, if that is missing, (1 plus 2)")

    def test_part_of_a_list_or_text(self):
        self.check("a = []\nb = a[1..-1]\nc = a[1..2]", "Set a to an empty list", "Set b to the part of a from position 1 on",
                   "Set c to the part of a picked by the numbers from 1 to 2")

    def test_a_block_in_a_chain_is_said_once(self):
        got = said("a = []\na.map! { |x|\n  y = x\n  y\n}.sort! { |p, q|\n  r = p\n  r <=> q\n}.map! { |d| d }")
        self.assertEqual(len([x for x in got if x.startswith("The function given p and q")]), 1, got)

    def test_a_function_that_stands_last_is_given_back(self):
        self.check("def m\n  lambda { |e|\n    x = e\n    x\n  }\nend", "Define the function m", "Return a function given e, shown below",
                   "The function given e", "Set x to e", "Give back x from the function handed to lambda")
        self.assertIn("Return a function given e, shown below", said("def m\n  ->(e) {\n    x = e\n    x\n  }\nend"))
        self.assertIn("Return the result of calling open with 1, handing it the steps below", said("def m\n  open(1) do\n    go!\n  end\nend"))

    def test_private_in_front_of_a_definition(self):
        for word, words in (("private", "Let only this class use the function defined here"), ("public", "Let all code use the function defined here")):
            report = analyze_code.analyze(f"class A\n  {word} def t(a, b = nil)\n    a\n  end\nend".encode(), filetypes.LANGUAGES["ruby"], "t")
            self.assertEqual(*report["build"]["explained"])
            self.assertIn(words, [x["body"] for f in report["functions"] for x in f["rows"]])

    def test_the_running_program_and_a_class_of_its_own(self):
        self.check("a = 1\nx = $$", "Set a to 1", "Set x to the number of the running program")
        self.check("x = class << Time; self; end", "Set x to the class that belongs to Time alone")

    def test_several_steps_in_brackets(self):
        self.check("a = []\na << (s = 1\n  f(s))", "Set a to an empty list", "Add (the result of calling f with s, after first working out (s (now set to 1))) to the end of a")

    def test_next_as_one_side_of_a_choice(self):
        got = said("a = []\nb = a.map { |x| x ? x : next }")
        self.assertIn("If x is set", got)
        self.assertIn("Leave the function handed to map", got)

    def test_a_class_after_when(self):
        self.assertIn("Case x is a kind of Array or String", said("x = 1\ncase x\nwhen Array, String then 1\nend"))
        self.assertIn("Case x is a kind of Hash or x is nothing (nil)", said("x = 1\ncase x\nwhen Hash, nil then 1\nend"))
        self.assertIn("Case MAX", said("x = 1\ncase x\nwhen MAX then 1\nend"))

    def test_what_super_gives_keeps_to_itself(self):
        self.assertIn("Return the text (the result of calling x, using the version in the class this one is based on) as text then \"!\"",
                      said("class A < B\n  def x\n    super.to_s + \"!\"\n  end\nend"))

    def test_private_does_not_reach_the_classes_own_functions(self):
        self.assertIn("Define the function z of A itself, which all code can use", said("class A\n  private\n  def self.z = 1\nend"))

    def test_super(self):
        self.check("class A < B\n  def m(x)\n    super\n    nil\n  end\nend", "Define the class A, based on B", "Define the function m",
                   "Call m with the same values as this function was given, using the version in the class this one is based on", "Return nothing (nil)")

    def test_long_text(self):
        self.check("x = <<~T\n  a\n  b\nT", "Set x to \"a\\nb\"")

    def test_what_is_not_explained_is_not_guessed(self):
        for code, line in (("x = $;\n", "$;"), ("def m\n  a = = 2\nend", "a = = 2")):
            report = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["ruby"], "t")
            rows = [x for f in report["functions"] for x in f["rows"]]
            self.assertTrue(any(x["tag"] == "Review" and line in x["body"] for x in rows), [x["body"] for x in rows])
            self.assertLess(*report["build"]["explained"])
            self.assertFalse(any(x["body"].startswith("Set a") for x in rows))


if __name__ == "__main__":
    unittest.main()
