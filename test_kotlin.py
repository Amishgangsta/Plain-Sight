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
"""The tests of rules/kotlin.py."""
import unittest

from language_checks import checks
from test_everyday import read
from test_sentences import CALLS, NEW, PARTS, SIGNS, SUMS

SHAPES = CALLS + SUMS + PARTS + SIGNS[:2] + [
    (3, 2, [3, 2, 2], "if ({}) {} else {}"), (2, 3, [4, 3], "{} ?: {}"), (1, 1, [1], "{{ q -> {} }}"), (1, 20, [20], "{}!!"), (1, 14, [15], "!{}"),
    (2, 20, [20, 0], "{}?.m({})"), (1, 20, [20], "{}?.k"), (2, 8, [9, 9], "{}..{}"), (2, 8, [9, 9], "{} until {}"), (2, 7, [8, 8], "{} in {}"),
    (1, 14, [14], "{} as T"), (1, 14, [14], "{} as? T"), (1, 9, [10], "{} is T"), (2, 6, [7, 7], "{} == {}"), (2, 20, [0, 0], "listOf({}, {})"),
    (2, 20, [20, 0], "{}.map {{ {} }}"), (2, 20, [20, 0], "{}.filter {{ {} }}"), (1, 20, [0], "Thing({})"), (1, 10, [11], '"x" + {}'), (1, 20, [0], '"a${{{}}}b"'),
    (2, 20, [0, 0], "maxOf({}, {})"), (2, 20, [20, 0], "{}.split({})"), (1, 20, [20], "{}.toInt()"), (2, 20, [0, 0], "f({}, w = {})")]

Common = checks("kotlin", "kt", expected={
    "Definitions": ["Use File from java.io", "The fixed value TAX is 0.19", "Define the record Item", "Each object has count (Int), normally 0 (it may change later)", "The choices are SMALL and LARGE",
                    "Define the class Shop", "Each object has log (File), given its value later (it may change later). Marked as: only for this class", "Only this class can change sales",
                    "Each object has title (String), worked out on first use as the text \"Shop of \" then owner"],
    "Shop.add": ["Stop with an error unless item’s count is greater than 0. The error says \"nothing to add\"", "Set the entry at item’s name in stock to item"],
    "Shop.price": ["Set item to the entry at name in stock", "If item is not set", "Return net times (1 plus TAX) if item’s count is greater than 0, otherwise 0.0"],
    "Shop.load": ["Take the items name and count, in this order, from line split at each \",\"", "Skip to the next loop round",
                  "If the preceding steps raise NumberFormatException (called e), handle it here"],
    "Shop.describe": ["Choose a case using size", "Case Size.SMALL", "Return \"small\""],
    "Shop.rate": ["Choose the first case that holds", "Otherwise, if count is between 1 and 5", "If no case matches", "Repeat 2 times"],
    "main": ["Set shop to a new Shop using \"Randy\"", "Print the result of calling total with the list 1.5 and 2.0"],
}, links=("main", "Shop.add"), good="fun f%d(a: Int): Int {\n    return a + %d\n}\n", bad="class ( {{ ;\n",
    deep=("val a = ", "(", "1", ")", "", "if (a) {\n"), once=r"^(?:package|import) .*$", shapes=SHAPES, around=("fun t() {", "x = {}", "}"))


def said(code, name=None):
    """The sentences of a piece of code: of the function `name`, or all of them."""
    report = read("kotlin", code)
    assert not report["build"]["faults"], report["build"]["faults"]
    return [x["body"] for f in report["functions"] if name is None or f["name"] == name for x in f["rows"]]


def inside(line):
    return said("fun t() {\n" + line + "\n}\n", "t")


class Kotlin(unittest.TestCase):
    def test_a_not_in_front_binds_to_what_is_next_to_it(self):
        self.assertEqual(inside("x = !a && b"), ["Set x to whether a is not true and b is true"])
        self.assertEqual(inside("x = -a + b"), ["Set x to negative a plus b"])

    def test_a_call_after_elvis_belongs_to_the_last_part(self):
        self.assertEqual(inside("x = a ?: emptyList<Int>()"), ["Set x to a or, if that is missing, an empty list"])

    def test_missing_values(self):
        self.assertEqual(inside("x = a!!.b"), ["Set x to b of (a, stopping the program if it is missing)"])
        self.assertEqual(inside("x = a?.b"), ["Set x to b of a (if there is one)"])
        self.assertEqual(inside("a?.stop()"), ["If a is set: Call stop on a"])
        self.assertEqual(inside("val x = a ?: return"), ["Set x to a", "If x is not set", "Leave this function"])
        self.assertEqual(inside("val x = a ?: throw E()"), ["Set x to a", "If x is not set", "Stop t and raise a new E"])

    def test_one_thing_or_the_other(self):
        self.assertEqual(inside("a?.let { f(it) } ?: g()"), ["If a is set: do the steps below with a, called it", "Call f with it", "If its result is not set", "Call g"])

    def test_names_that_look_like_modifiers(self):
        self.assertEqual(inside("open(x)\nfinal = true"), ["Call open with x", "Set final to true"])

    def test_when_as_a_value(self):
        self.assertEqual(said("fun t(a: Int) = when (a) {\n    1 -> \"x\"\n    in 2..3 -> \"y\"\n    else -> \"z\"\n}\n", "t"),
                         ["Choose a case using a", "Case 1", "Return \"x\"", "Case a value in the numbers from 2 to 3", "Return \"y\"", "If no case matches", "Return \"z\""])

    def test_in_and_is_on_their_own_lines(self):
        rows = said("fun t(a: Any) {\n    when (a) {\n        \"q\" -> f()\n        is Int -> g()\n        !in s -> h()\n    }\n}\n", "t")
        self.assertEqual(rows, ["Choose a case using a", "Case \"q\"", "Call f", "Case anything of the kind Int", "Call g", "Case a value not in s", "Call h"])

    def test_a_loop_inside_a_loop_of_the_same_name(self):
        self.assertEqual(inside("a.forEach { x -> x.forEach { y -> g(y) } }"), ["For each x in a", "For each y in x", "Call g with y"])
        self.assertEqual(inside("a.forEachIndexed { i, x -> x.forEachIndexed { j, y -> g(y) } }"),
                         ["For each i and x in a", "For each j and y in x", "Call g with y"])

    def test_a_constructor_on_a_line_of_its_own(self):
        for head in ("class E<T : Enum<T>>\ninternal constructor(\n", "internal class E\n@JvmOverloads\nconstructor(\n",
                     "class E<C : M<T?>, T>\nprivate constructor("):
            rows = said(head + "  private val a: T?,\n) : J<T>() {\n  val x = 1\n}\n")
            self.assertIn("Each object has x, starting as 1", rows, head)
            self.assertTrue(any(r.startswith("Each object has a (") for r in rows), rows)
        self.assertIn("Mark the definition below with JvmOverloads", said("class J\n@JvmOverloads\nconstructor(\n  val a: S,\n) : T {\n}\n"))

    def test_text_with_plain_dollars(self):
        self.assertEqual(inside('x = $$"{ $a }"'), ['Set x to "{ $a }"'])

    def test_a_cast_on_the_next_line(self):
        self.assertEqual(inside("  val x = a.b\n    as I.M\n  g()"), ["Set x to a’s b treated as I.M", "Call g"])

    def test_a_local_called_set(self):
        self.assertEqual(inside("val set = L()\nadd(1)\nset"), ["Set set to a new L", "Call add with 1", "Work out set"])

    def test_not_in_front_of_a_name_that_starts_with_is(self):
        self.assertEqual(inside("if (!isDone) g()")[0], "If isDone is not true")
        self.assertEqual(inside("when { !isDone -> g() }")[1], "If isDone is not true")

    def test_a_part_that_is_not_kept(self):
        self.assertEqual(inside("val (q, _) = p"), ["Take the items q and a part that is not kept, in this order, from p"])
        self.assertEqual(inside("for ((_, v) in m) g(v)")[0], "For each a part that is not kept and v in m")

    def test_apply_and_also_give_the_value_itself(self):
        self.assertEqual(inside("y = x.apply { a = 1 }"), ["Set y to x, after doing this to it: set a to 1"])
        self.assertEqual(inside("y = x.also { log(it) }"), ["Set y to x, after doing this to it: call log with it"])
        self.assertEqual(inside("f(x.apply { a = 1 }, 2)"), ["Call f with (x, after doing this to it: set a to 1) and 2"])
        self.assertEqual(inside("y = make(a(1, 2)).apply { b = 1 }"),
                         ["Set y to (the result of calling make with the result of calling a with 1 and 2), after doing this to it: set b to 1"])

    def test_let_with_and_run_give_what_the_function_gives(self):
        self.assertEqual(inside("y = x.let { it + 1 }"), ["Set y to it plus 1, where it is x"])
        self.assertEqual(inside("y = with(x) { size + 1 }"), ["Set y to size plus 1, worked out on x"])
        self.assertEqual(inside("y = run { 1 + 2 }"), ["Set y to 1 plus 2"])

    def test_the_items_of_a_list_are_named(self):
        self.assertEqual(inside("y = a.filter { x -> x > 2 }"), ["Set y to the items (each called x) of a for which x is greater than 2"])
        self.assertEqual(inside("y = a.count { x -> x.ok }"), ["Set y to the number of items (each called x) of a for which x’s ok is true"])

    def test_types_written_on_a_call_are_not_comparisons(self):
        self.assertEqual(inside("find<B>(id).apply { a = 1 }"), ["Do the steps below on the result of calling find<B> with id", "Set a to 1"])
        self.assertEqual(inside("find<B>(id).go()"), ["Call find<B> with id, then go"])

    def test_an_error_that_is_not_given_a_name(self):
        rows = inside("try { g() } catch (_: E) { h() }")
        self.assertIn("If the preceding steps raise E, handle it here", rows)

    def test_a_comma_after_the_last_one(self):
        self.assertEqual(inside("x = a[\n  b,\n]"), ["Set x to the entry at b in a"])

    def test_it_is_the_value_handed_in(self):
        self.assertEqual(inside("x = a.filter { it.n > 1 }"), ["Set x to the items (each called it) of a for which n of it is greater than 1"])
        self.assertEqual(inside("x = a.map { p -> p.n }"), ["Set x to p’s n, for each p in a"])

    def test_scope_functions(self):
        self.assertEqual(inside("a?.let { f(it) }"), ["If a is set: do the steps below with a, called it", "Call f with it"])
        self.assertEqual(inside("a.apply { n = 1 }"), ["Do the steps below on a", "Set n to 1"])
        self.assertEqual(inside("launch { f() }"), ["Start this at the same time, without waiting for it: the steps below", "Call f"])

    def test_capital_names(self):
        self.assertEqual(inside("x = Shop(1)"), ["Set x to a new Shop using 1"])
        # A function of this file with a capital is a function, not a new object. So is a call that is a step of its own.
        self.assertEqual(said("fun Row() {}\nfun t() {\n    x = Row()\n    Text(\"a\")\n}\n", "t"), ["Set x to the result of calling Row", "Call Text with \"a\""])

    def test_classes(self):
        rows = said("class A(private val r: R, n: Int = 2) : B(n) {\n    companion object {\n        const val K = \"k\"\n    }\n    constructor() : this(R())\n}\n", "Definitions")
        self.assertEqual(rows, ["Define the class A, based on B", "Each object has r (R). Marked as: only for this class", "Setting up a new A needs n (Int), normally 2",
                                "Start with the setup of the class this one is based on, using n",
                                "The following belongs to the class A itself, not to each object", "The fixed value K is \"k\"", "Define how a new A is set up"])

    def test_extensions_and_getters(self):
        self.assertEqual(said("val String.size2: Int\n    get() = length * 2\n", "Definitions"),
                         ["Add to the type String", "It has size2 (Int)", "Define what reading size2 gives"])
        self.assertEqual(said("fun String.twice() = this + this\n"), ["Add to the type String", "Define the function twice", "Return this object plus this object"])

    def test_multiplatform_words_and_annotation_classes(self):
        report = read("kotlin", "@Retention(R.RUNTIME)\nannotation class Io\nactual class A internal actual constructor(\n    internal actual val d: Int,\n) : B {\n}\n")
        self.assertEqual(report["issues"], [])
        self.assertIn("Define the label Io, to mark other code with", [x["body"] for x in report["functions"][0]["rows"]])

    def test_work_handed_on(self):
        rows = said("class A : B by make() {\n    val n = 1\n}\n")
        self.assertEqual(rows, ["Define the class A, based on B", "It hands the work of B on to make()", "Each object has n, starting as 1"])

    def test_a_script(self):
        report = read("kotlin", "plugins {\n    id(\"x\")\n}\ndependencies {\n    implementation(libs.a)\n}\n")
        self.assertEqual(report["functions"][0]["name"], "Top-level code")
        self.assertIn("Call implementation with libs’s a", [x["body"] for x in report["functions"][0]["rows"]])

    def test_what_is_not_understood_is_marked(self):
        # A line that starts with a minus is a statement of its own, which the parser joins to the line before.
        rows = inside("x = y\n    -z")
        self.assertTrue(rows[0].startswith("Set x to the code “"), rows)
        rows = said("fun t() {\n    ) ] = qq ?\n    g()\n}\n")
        self.assertTrue(any(r.startswith("Not explained: ") for r in rows), rows)
        for text in ("e($)\n", "val a = U$%u\n", "package l\nimport\nt o.k"):  # damaged calls, signs and imports: marked, and no rule fails
            report = read("kotlin", text)
            self.assertEqual(report["build"]["faults"], [], text)
            self.assertTrue(any(x["tag"] == "Review" for f in report["functions"] for x in f["rows"]), text)
        report = read("kotlin", "fun t( {\n  ??? = = x\n")
        self.assertTrue(report["issues"])
        self.assertLess(*report["build"]["explained"])


if __name__ == "__main__":
    unittest.main()
