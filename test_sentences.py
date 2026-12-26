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
"""Different code must not read the same: "f(a + 1)" and "f(a) + 1" need different sentences.

Builds many small expressions in each language and looks for a sentence that two of them share."""
import collections, random, unittest

import analyze_code, filetypes

# What the shapes are made of: how many parts, how tightly the result holds together, how tightly each part must, and the code.
CALLS = [(1, 20, [0], "f({})"), (2, 20, [0, 0], "f({}, {})")]
SUMS = [(2, 10, [10, 11], "{} + {}"), (2, 10, [10, 11], "{} - {}"), (2, 12, [12, 13], "{} * {}"), (2, 7, [8, 8], "{} > {}")]
PARTS = [(2, 20, [20, 0], "{}[{}]"), (2, 20, [20, 0], "{}.m({})"), (1, 20, [20], "{}.k"), (1, 14, [15], "-{}")]
WORDS = [(2, 4, [4, 5], "{} and {}"), (2, 3, [3, 4], "{} or {}")]
SIGNS = [(2, 4, [4, 5], "{} && {}"), (2, 3, [3, 4], "{} || {}"), (3, 2, [3, 2, 2], "{} ? {} : {}")]
NEW = [(1, 19, [0], "new Thing({})"), (2, 19, [0, 0], "new Thing({}, {})"), (1, 10, [11], '"x" + {}')]
SHAPES = {
    "python": CALLS + SUMS + PARTS + WORDS + [
        (1, 20, [0], "Thing({})"), (2, 20, [0, 0], "Thing({}, {})"), (3, 2, [3, 3, 2], "{} if {} else {}"), (2, 20, [0, 0], "[{}, {}]"),
        (2, 20, [0, 0], '{{"u": {}, "v": {}}}'), (1, 1, [1], "lambda q: {}"), (2, 20, [0, 0], "f({}, w={})"), (2, 20, [1, 3], "[{} for q in {}]"),
        (1, 20, [0], "str({})"), (1, 20, [0], "len({})"), (2, 20, [0, 0], "max({}, {})"), (2, 20, [20, 0], "{}.split({})"), (2, 20, [20, 0], "{}[:{}]")],
    "typescript": CALLS + SUMS + PARTS + SIGNS + NEW + [
        (1, 1, [1], "q => {}"), (2, 20, [0, 0], "[{}, {}]"), (2, 20, [0, 0], "{{u: {}, v: {}}}"), (2, 20, [20, 0], "{}.map(q => {})"),
        (1, 20, [0], "String({})"), (2, 20, [20, 0], "{}.split({})"), (1, 20, [13], "({} as T)"), (2, 20, [20, 0], "{}.toFixed({})"), (1, 20, [20], "{}.length")],
    "java": CALLS + SUMS + PARTS + SIGNS + NEW + [
        (1, 1, [1], "q -> {}"), (1, 14, [14], "(long) {}"), (1, 20, [20], "{}.length"), (2, 20, [0, 0], "Math.max({}, {})"), (2, 20, [20, 0], "{}.split({})")],
    "csharp": CALLS + SUMS + PARTS + SIGNS + NEW + [
        (1, 1, [1], "q => {}"), (1, 14, [14], "(long) {}"), (1, 20, [20], "{}.Length"), (2, 20, [0, 0], "Math.Max({}, {})"), (2, 20, [20, 0], "{}.Split({})")],
    "c": CALLS + SUMS + PARTS + SIGNS + [(1, 14, [14], "(long) {}"), (1, 20, [0], "strlen({})"), (1, 14, [14], "&{}")],
    "sql": CALLS + SUMS + WORDS + [
        (1, 14, [15], "-{}"), (1, 20, [0], "sum({})"), (2, 20, [0, 0], "round({}, {})"), (2, 20, [0, 0], "coalesce({}, {})"), (1, 20, [0], "CAST({} AS text)"),
        (2, 20, [0, 0], "CASE WHEN {} > 0 THEN {} ELSE 0 END"), (3, 20, [0, 0, 0], "replace({}, {}, {})"), (2, 10, [10, 11], "{} || {}"), (2, 7, [8, 0], "{} IN ({}, 1)")],
}
AROUND = {"python": ("", "x = {}", ""), "typescript": ("", "x = {};", ""), "java": ("class T { void t() {", "x = {};", "}}"),
          "csharp": ("class T { void t() {", "x = {};", "}}"), "c": ("void t(void) {", "x = {};", "}"), "sql": ("", "SELECT {} FROM t;", "")}


def write(tree, need=0):
    """The code of a tree, with brackets only where they are needed."""
    if isinstance(tree, str):
        return tree
    (_, holds, needs, code), *parts = tree
    text = code.format(*map(write, parts, needs))
    return f"({text})" if holds < need else text


def expressions(shapes, count):
    """Every shape with every other shape in each of its places, then some deeper ones, drawn the same way each time."""
    draw, trees = random.Random(1), []
    for outer in shapes:
        trees.append([outer, *["x"] * outer[0]])
        for at in range(outer[0]):
            for inner in shapes:
                parts = ["x"] * outer[0]
                parts[at] = [inner, *["x"] * inner[0]]
                trees.append([outer, *parts])
    small = list(trees)
    while len(trees) < count:
        outer = draw.choice(shapes)
        trees.append([outer, *(draw.choice(small) if draw.random() < 0.5 else "x" for _ in range(outer[0]))])

    def named(tree, names):
        return next(names) if tree == "x" else [tree[0], *(named(p, names) for p in tree[1:])]
    return list(dict.fromkeys(write(named(t, iter("abcdeghijlmno" * 3))) for t in trees))


class Sentences(unittest.TestCase):
    def test_different_code_reads_differently(self):
        for name, shapes in SHAPES.items():
            with self.subTest(name):
                codes = expressions(shapes, 1500)
                first, line, last = AROUND[name]
                source = "\n".join([first, *(line.replace("{}", c) for c in codes), last]) + "\n"
                report = analyze_code.analyze(source.encode(), filetypes.LANGUAGES[name], "t")
                self.assertEqual(report["issues"], [])
                said = collections.defaultdict(str)
                for f in report["functions"]:
                    for row in f["rows"]:
                        said[row["line"]] += row["body"] + "\n"
                same = collections.defaultdict(list)
                for at, code in enumerate(codes, 2):
                    self.assertTrue(said[at], code)
                    same[said[at]].append(code)
                self.assertEqual({s: c for s, c in same.items() if len(c) > 1}, {})


if __name__ == "__main__":
    unittest.main()
