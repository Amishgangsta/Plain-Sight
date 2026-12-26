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
"""python -m unittest test_meaning

Sentences that once said something else than the code does, in every language they were found in."""
import time, unittest

import analyze_code, filetypes


def report(language, code):
    found = analyze_code.analyze(code.encode(), filetypes.LANGUAGES[language], "t")
    assert found["build"].get("faults", []) == [], found["build"]["faults"]
    return found


def said(language, code):
    return [row["body"] for f in report(language, code)["functions"] for row in f["rows"]]


class Meaning(unittest.TestCase):
    def says(self, language, code, *wanted):
        found = said(language, code)
        for sentence in wanted:
            self.assertIn(sentence, found, code)

    def test_a_minus_before_a_power(self):
        self.says("python", "y = -x ** 2\nz = (-x) ** 2\n", "Set y to negative (x to the power of 2)", "Set z to (negative x) to the power of 2")
        self.says("php", "<?php\n$y = -$x ** 2;\n$z = (-$x) ** 2;\n", "Set $y to negative ($x to the power of 2)", "Set $z to (negative $x) to the power of 2")

    def test_what_a_sum_goes_on_from(self):
        self.says("c", "void f(int a, int b) {\n  int x = a++ - b;\n}\n", "Set x to (a, which then goes up by one) minus b")
        self.says("python", "v = a // b * c\nw = a % b + c\n", "Set v to (a divided by b, rounded down) times c", "Set w to (a remainder after dividing by b) plus c")
        self.says("java", "class T { void f() {\n  x = (int) a / b;\n  y = Math.sqrt(a) / b;\n} }\n", "Set x to (a converted to int) divided by b",
                  "Set y to (the square root of a) divided by b")

    def test_and_beside_or(self):
        self.says("python", "if a and b or c:\n  pass\n", "If (a is set and b is set) or c is set")

    def test_the_same_thing_or_the_same_value(self):
        self.says("java", "class T { boolean f() {\n  return a.equals(b);\n} }\n", "Return whether a has the same value as b")
        self.says("objc", "void t(void) {\n  if (a == b) return;\n  if ([a isEqual:b]) return;\n}\n", "If a equals b", "If a has the same value as b")

    def test_a_value_or_another(self):
        for language in ("c", "objc"):
            self.says(language, "void t(int a) {\n  int b = a ?: 7;\n  a ?: g();\n}\n", "Set b to a or, if that is zero or nothing, 7")
        self.says("c", "void t(int a) {\n  a ?: g();\n}\n", "If a is not set: Call g")

    def test_functions_of_c_are_no_new_objects(self):
        self.says("swift", "func f() {\n  let r = CGRectMake(0, 0, 1, 1)\n  if AXIsProcessTrusted() { return }\n  let p = Point(x: 1)\n  let u = UUID()\n}\n",
                  "Set r to the result of calling CGRectMake with 0, 0, 1 and 1", "If the result of calling AXIsProcessTrusted is true", "Set p to a new Point using x: 1", "Set u to a new UUID")

    def test_only_a_processor_that_stands_out_is_named(self):
        go = report("asm", '#include "textflag.h"\n\nTEXT ·f(SB),NOSPLIT,$0-16\n\tMOVD R3, R2\n\tADD R0, R1, R20\n\tRET\n')
        self.assertIn("Go’s own assembly language", go["issues"][0])
        unsure = report("asm", "start:\n  ld r1, x\n  st r1, y\n  nop\n")
        self.assertEqual(unsure["issues"], ["PlainSight cannot tell which processor this file is written for, so its instructions are not explained."])

    def test_data_in_a_rust_macro(self):
        self.says("rust", 'fn f() {\n  let a = json!({\n    "id": x,\n    "tags": ["a", null],\n  });\n}\n',
                  'Set a to what the macro json makes of a group with "id" set to x and "tags" set to the list "a" and nothing (null)')

    def test_other_files_that_end_in_cs(self):
        for text in ("% Czech words\n\\patterns{\n.a2\n}\n", '// words\nAptitude::Sections\n{\n  Unknown "x";\n};\n'):
            self.assertIsNone(filetypes.language_of("hyphen.cs", text))
        self.assertEqual(filetypes.language_of("a.cs", "using System;\nclass A { }\n").id, "csharp")

    def test_a_file_that_is_something_else(self):
        poem = "Shall I compare thee to a summer's day?\nThou art more lovely and more temperate:\nRough winds do shake the darling buds of May,\n"
        self.assertEqual(report("python", poem)["issues"][0], "Most of this file could not be read as Python. It may be something else.")

    def test_a_file_in_the_home_folder(self):
        self.says("bash", 'if [ -f ~/.bashrc ]; then\n  . ~/.bashrc\nfi\n', 'If the file ".bashrc" in your home folder exists')


    def test_a_question_mark_that_gives_a_number(self):
        self.says("ruby", 'a = File.size?("x") || 0\nb = n.nonzero? || 1\nc = s.include?("x") || d\n',
                  'Set a to the result of calling size? on File with "x" or, if that is missing or false, 0',
                  "Set b to the result of calling nonzero? on the result of calling n or, if that is missing or false, 1",
                  'Set c to true if the result of calling s contains "x", otherwise the result of calling d')

    def test_entries_picked_out_of_a_value_handed_in(self):
        self.says("matlab", "function e = f(d, k)\n  d(isinf(d)) = NaN;\n  d(k) = 5;\n  e = d(isnan(d));\n  g = d(k);\nend\n",
                  "Set the entries of d where d is infinite to not a number", "Set what is at k in d to 5", "Set e to the entries of d where d is not a number", "Set g to what is at k in d")
        # Here f may just as well be a function.
        self.says("matlab", "function r = g(f, x)\n  r = f(isnan(x));\n  s = f(f > 2);\n  t = f(isinf(f));\nend\n",
                  "Set r to what f gives for whether x is not a number", "Set s to the entries of f where f is greater than 2", "Set t to the entries of f where f is infinite")

    def test_bits_compared_with_a_number(self):
        found = said("vbnet", "Class A\n  Sub B()\n    If (flags And Mask) <> 0 Then C()\n    y = (flags And Mask) = Mask\n    If (flags And Not Mask) = 0 Then D()\n"
                              "    If 0 = (flags And Not (Mask Or Two)) Then F()\n    If flags And Mask Then E()\n  End Sub\nEnd Class\n")
        for sentence in ("If flags and Mask have a bit in common", "Set y to whether (the bits set in both flags and Mask) equals Mask", "If flags and (Mask with every bit flipped) have no bit in common",
                         "If 0 equals (the bits set in both flags and ((Mask combined with Two) with every bit flipped))",
                         "If flags is true and Mask is true (both sides are always worked out; if they are numbers, their bits are combined)"):
            self.assertIn(sentence, found)

    def test_a_package_kept_as_a_file(self):
        self.says("toml", '[tool.poetry.dependencies]\na = { path = "../dist/a-0.1.0-py3-none-any.whl" }\nb = { path = "../b" }\n',
                  'It comes from the file "../dist/a-0.1.0-py3-none-any.whl"', 'It comes from the folder "../b"')

    def test_which_side_is_flipped(self):
        for language, code in dict(c="void f(int x, int m) {\n  x = x & ~m;\n}\n", java="class T { void f() {\n  x = x & ~m;\n} }\n").items():
            self.says(language, code, "Set x to the bits set in both x and (m with every bit flipped)")


class NothingIsLost(unittest.TestCase):
    def test_only_a_sure_processor_is_named(self):
        # PA-RISC: some of its words are those of PowerPC as well.
        code = "f:\n  copy %r3, %r1\n  std %r1, 8(%r30)\n  ldo 64(%r30), %r30\n  std %r4, 16(%r3)\n  ldd 0(%r26), %r19\n  extrd,u %r31, 63, 8, %r21\n  cmpib,=,n 0, %r21, done\n  std %r5, 8(%r4)\n  bve (%r2)\n  ldd,mb -64(%r30), %r3\n"
        issues = report("asm", code)["issues"]
        self.assertTrue(any("cannot tell which processor" in i for i in issues), issues)
        code = "f:\n  mflr 0\n  stwu 1, -16(1)\n  stw 0, 20(1)\n  lwz 0, 20(1)\n  mtlr 0\n  addi 1, 1, 16\n  blr\n"
        self.assertTrue(any("(PowerPC)" in i for i in report("asm", code)["issues"]))

    def test_marks_in_front_of_dart_code(self):
        def rows(code):
            return [(r["line"], r["body"]) for f in report("dart", code)["functions"] for r in f["rows"]]

        found = rows("@Tags(['x'])\n@TestOn('vm')\nlibrary;\n\nimport 'dart:io';\n")
        self.assertEqual([n for n, _ in found], [1, 2, 3, 5])
        self.assertIn("Tags", found[0][1])
        self.assertIn("TestOn", found[1][1])
        found = rows("@TestOn('vm')\n// why\nlibrary foo;\nimport 'a.dart';\n")
        self.assertEqual([n for n, _ in found], [1, 3, 4])
        for code in ("class A {}", "abstract class A {}", "enum A { b, c }", "mixin A {}", "extension A on int {}", "typedef A = int;"):
            found = rows(f"@immutable\n@Other(1)\n{code}\n")
            self.assertEqual(found[:2], [(1, "Mark the definition below with immutable"), (2, "Mark the definition below with Other: 1")], code)
        self.assertIn((2, "The choice b"), rows("enum A {\n  @Value('x') b,\n  c }\n"))

    def test_marks_in_front_of_kotlin_code(self):
        code = "class A {\n  fun a(): Int = 1\n}\n\nfun b(x: Int) =\n    c(x).also { d -> x.invoke(d) }\n\n@OptIn(K::class)\nprivate fun A.e(p: P) {\n  val s: List<S> = f(p)\n}\n"
        self.assertIn("Mark the definition below with OptIn: the type K", said("kotlin", code))
        self.assertNotIn("Work out the type K", said("kotlin", code))

    """Code that cannot be read is marked "Not explained". It never disappears without a word."""

    def marked(self, language, code):
        """The numbers of the lines marked "Not explained"."""
        r = report(language, code)
        return {n for f in r["functions"] for x in f["rows"] if x["tag"] == "Review" for n in range(x["line"], x["end"] + 1)}, r

    def test_a_stray_entry_in_yaml(self):
        lines, r = self.marked("yaml", "a: 1\nb: 2\n- bad\n- c: 3\nd: 4\n")
        self.assertEqual(lines, {3, 4})
        self.assertEqual(r["build"]["explained"], [3, 5])
        self.assertEqual(r["issues"][0], "Line 3: this part could not be read as YAML.")

    def test_lines_the_parser_drops(self):
        self.assertEqual(self.marked("yaml", "a:\n  b: 1\n c: 2\nd: 3\n")[0], {1, 2, 3})

    def test_entries_under_a_key_need_no_indent(self):
        lines, r = self.marked("yaml", "a: [1\nitems:\n- x\n- y\nb: 2\n")
        self.assertEqual((lines, r["build"]["explained"]), ({1}, [4, 5]))

    def test_a_css_rule_that_is_not_closed(self):
        lines, r = self.marked("css", ":root {\n  --a: red;\n\nbody {\n  margin: 0;\n}\n<x\na:hover {\n  color: red;\n}\n")
        self.assertEqual(lines, set(range(1, 11)))
        self.assertEqual(r["build"]["explained"][0], 0)

    def test_a_webassembly_header_that_is_not_closed(self):
        lines, _ = self.marked("wasm", "(module\n (func $p (param \n  (i32.load offset=64\n   (i32.mul (local.get 0) (i32.const 4))))\n (func $q (result i32) i32.const 1)\n)")
        self.assertTrue({2, 3, 4} <= lines, lines)

    def test_an_sql_function_without_its_semicolon(self):
        body = "AS $$\nBEGIN\n  RETURN 1;\nEND;\n$$ LANGUAGE plpgsql"
        r = report("sql", f"CREATE FUNCTION f(a INTEGER) RETURNS INTEGER {body}\n\nCREATE FUNCTION g(p INTEGER) RETURNS INTEGER {body};\n")
        rows = {n for f in r["functions"] for x in f["rows"] for n in range(x["line"], x["end"] + 1)}
        self.assertTrue({3, 7, 9} <= rows, rows)


class Marks(unittest.TestCase):
    says = Meaning.says

    def test_if_available_keeps_to_its_brackets(self):
        self.says("typescript", "const x = (a?.b).c;", "Set x to c of (a’s b, if available)")
        self.says("typescript", "const x = a?.b.c;", "Set x to a’s b’s c, if available")

    def test_two_processors_with_the_same_words(self):
        r = report("asm", "start:\n lda #1\n sta $20\n ldx #2\n inx\n dex\n jsr go\n clc\n rts\n lda #3\n sta $21\n")
        self.assertEqual(r["issues"], ["This file is written for a processor PlainSight does not read (6502 or 6800), so its instructions are not explained."])

    def test_stx_and_ldx_do_not_prove_sparc(self):
        r = report("asm", "\tstx r3, [r4]\n\tldx r5, [r6]\n\tstx r3, [r4]\n")
        self.assertEqual(r["issues"], ["PlainSight cannot tell which processor this file is written for, so its instructions are not explained."])

    def test_notices_about_a_whole_file_can_be_translated(self):
        good = bytes.fromhex("0061736d0100000001050160017f017f03020100070601026964" "0000" "0a0601040020000b")
        r = analyze_code.analyze(good[:-3], filetypes.LANGUAGES["wasm"], "t")
        self.assertTrue(r["issues"], r)
        self.assertTrue(all(i in r["said"] for i in r["issues"]), r["issues"])
        self.assertIn(report("python", "Shall I compare thee to a day?\nThou art more lovely and:\n")["issues"][0], report("python", "Shall I compare thee to a day?\nThou art more lovely and:\n")["said"])

    def test_ruby_and_or(self):
        self.says("ruby", "x = !@a && @b", "Set x to this object’s b if this object’s a is not set, otherwise false")
        self.says("ruby", "x = !@a || @b", "Set x to true if this object’s a is not set, otherwise this object’s b")
        self.says("ruby", "x = !@a && !@c && @b", "Set x to this object’s b if this object’s a is not set and this object’s c is not set, otherwise false")

    def test_ruby_power_of_a_negative_number(self):
        self.says("ruby", "x = (-2) ** 2", "Set x to (-2) to the power of 2")
        self.says("ruby", "x = -2 ** 2", "Set x to negative (2 to the power of 2)")

    def test_matlab_swaps(self):
        self.says("matlab", "x = a';", "Set x to a with rows and columns swapped (imaginary parts with the opposite sign)")
        self.says("matlab", "x = a.';", "Set x to a with rows and columns swapped, imaginary parts unchanged")
        self.says("matlab", "x = [1 2 3]';", "Set x to (the list 1, 2 and 3) with rows and columns swapped")


class Unclosed(unittest.TestCase):
    """Brackets and comments that are never closed, and settings of a function: marked or put into words, never passed over."""

    def rows(self, language, text):
        found = analyze_code.analyze(text.encode(), filetypes.LANGUAGES[language], "t")
        self.assertEqual(found["build"]["faults"], [])
        return [(r["line"], r["tag"], r["body"]) for f in found["functions"] for r in f["rows"]]

    def test_sql_says_every_setting_of_a_function(self):
        said = self.rows("sql", """CREATE FUNCTION f(a INTEGER) RETURNS INTEGER
SECURITY DEFINER
SET ROLE admin
SET time zone 'UTC'
TRANSFORM FOR TYPE hstore
BLAH BLAH nonsense
SET search_path = public, pg_temp
LANGUAGE plpgsql AS $$
BEGIN
  RETURN a;
END;
$$ STRICT
SET work_mem FROM CURRENT;
""")
        at = {n: b for n, _, b in said}
        self.assertEqual(at[2], "It runs with the rights of its owner, whoever calls it")
        self.assertIn("admin", at[3])
        self.assertIn("UTC", at[4])
        self.assertIn("hstore", at[5])
        self.assertIn((6, "Review", "Not explained: “BLAH BLAH nonsense”"), said)
        self.assertEqual(at[7], "While it runs, the setting “search_path” is “public, pg_temp”")
        self.assertIn("does not run", at[12])
        self.assertIn("what it is right now", at[13])

    def test_sql_different_rights_read_differently(self):
        for a, b in (("GRANT SELECT ON t TO bob;", "GRANT SELECT ON t TO bob WITH GRANT OPTION;"),
                     ("CREATE VIEW v AS SELECT a FROM t;", "CREATE VIEW v WITH (security_invoker=true) AS SELECT a FROM t;"),
                     ("CREATE FUNCTION f() RETURNS INT SECURITY DEFINER AS $$ SELECT 1 $$ LANGUAGE sql;", "CREATE FUNCTION f() RETURNS INT SECURITY INVOKER AS $$ SELECT 1 $$ LANGUAGE sql;")):
            self.assertNotEqual(self.rows("sql", a), self.rows("sql", b))

    def test_sql_open_bracket_is_marked(self):
        self.assertIn((1, "Review"), [r[:2] for r in self.rows("sql", "CREATE TABLE t (a INT;\nSELECT 1;\n")])
        said = self.rows("sql", "CREATE TABLE p (\n price numeric(10,2,\n qty int\n);\n")
        self.assertTrue(any(tag == "Review" and "qty" in b for _, tag, b in said), said)

    def test_css_open_bracket_says_nothing_false(self):
        for value in ("url(img.png", 'url("x.png"', "calc(100% - 10px"):
            for text in ("a {\n width: %s;\n color: red;\n}\n", "a { width: %s }\nc { d: e }\n"):
                said = self.rows("css", text % value)
                self.assertTrue(any(tag == "Review" for _, tag, _ in said), said)
                self.assertFalse(any(tag == "Setting" and b.startswith("Width") for _, tag, b in said), said)
        self.assertEqual(self.rows("css", "a {\n color: red;\n\nb {\n margin: 0;\n}\n")[0][:2], (1, "Review"))

    def test_open_comment_is_not_live_code(self):
        for language, code in dict(css="a{color:red}\n/* x\nc{display:none}", c="int a;\n/* x\nint hidden;", java="class A {}\n/* x\nclass Hidden {}", csharp="class A {}\n/* x\nclass Hidden {}", swift="let a = 1\n/* x\nlet hidden = 2",
                                   php="<?php\n$a = 1;\n/* x\n$hidden = 2;", rust="fn a() {}\n/* x\nfn hidden() {}", go="package a\n/* x\nvar hidden = 1", kotlin="val a = 1\n/* x\nval hidden = 1", dart="var a = 1;\n/* x\nvar hidden = 1;",
                                   typescript="let a = 1;\n/* x\nlet hidden = 1;", objc="int a = 1;\n/* x\nint hidden = 1;", sql="SELECT 1;\n/* x\nDROP TABLE hidden;").items():
            with self.subTest(language):
                first = 3 if language == "php" else 2
                said = [r for r in self.rows(language, code) if r[0] >= first]
                self.assertEqual([r[1] for r in said], ["Review"], said)

    def test_open_comment_around_a_closed_one(self):
        for language, code in dict(swift="let a = 1\n/* x /* y */\nfunc hidden() { go() }", kotlin="val a = 1\n/* x /* y */\nfun hidden() { go() }", dart="var a = 1;\n/* x /* y */\nvoid hidden() { go(); }",
                                   rust="fn a() {}\n/* x /* y */\nfn hidden() { go() }").items():
            with self.subTest(language):
                self.assertEqual([r[1] for r in self.rows(language, code) if r[0] >= 2], ["Review"])
                healthy = code.replace("*/", "*/ */")
                self.assertFalse([r for r in self.rows(language, healthy) if r[1] == "Review"])
                self.assertIn("go", str(self.rows(language, healthy)))

    def test_a_shortcut_for_a_text_with_a_comment_sign(self):
        said = self.rows("c", '#define FILES "/sys/*"\n#define MARK \'/*\'\n#define SITE "http://a//b"\nint f(void) { return 1; }\n')
        self.assertIn("/sys/*", said[0][2])
        self.assertIn((4, "Return", "Return 1"), said)
        self.assertFalse([r for r in said if r[1] == "Review"])
        self.assertIn((3, "Return", "Return 1"), self.rows("objc", '#define GLOB @"Documents/*"\n@implementation A\n- (int)f { return 1; }\n@end\n'))

    HEALTHY = dict(  # comment signs that begin no comment; what follows them is code
        c=("#endif // src/*", "#ifdef X // only for drivers/*\n#else // all of src/*\n#endif", "#include <stdio.h> // see /*", "#define A 1 // matches src/*", '#define A "/*"', "#define A '/*'", 'char *a = "/*"; // "',
           'char *a = "\\"/*";', "// it's in src/*", "int b = '\"'; // src/*", "/* one */ // two /*", "#define A \"\\\\\" // /*", "#include <sys/*.h>"),
        objc=("#import <a.h> // Frameworks/*", '#define GLOB @"Documents/*"'), java=('String a = "/*";', "// it's /*", "// a/*\nchar b = '\"';", 'String a = """\n /* "quoted" \n""";'),
        kotlin=('val a = "/*"', 'val a = """\n/*\n"""', "// /* a", "/* a /* b */ c */"), swift=('let a = "/*"', 'let a = """\n/*\n"""', "// it's /*", "/* a /* b */ c */"),
        csharp=('string a = @"c:\\";  // /*', 'string a = $"/*";', "// it's /*", "#region a // src/*\n#endregion"), rust=("fn b<'a>(c: &'a str) {} // /*", 'const A: &str = r#"/*"#;', "/* a /* b */ c */", 'const A: char = \'"\'; // /*'),
        go=("var a = `/*`", 'var a = "/*"', "// it's /*"), typescript=("let a = `/*`;", "let a = /\\/*x/;", "let a = 'src/**/*.ts';", "// it's /*"), php=("$a = '/*';", "# it's /*", '$a = "/*";'), dart=("var a = '/*';", "var a = \'\'\'/*\'\'\';", "// it's /*"),
        css=("a { background: url(x/*.png); }", 'a::before { content: "/*"; }'))
    CODE = dict(c="int code(void) { return 1; }", objc="int code(void) { return 1; }", java="class Code {}", kotlin="fun code() {}", swift="func code() {}", csharp="class Code {}", rust="fn code() {}", go="func code() {}", typescript="function code() {}",
                php="function code() {}", dart="void code() {}", css="code { color: red; }")

    def test_healthy_code_is_not_taken_for_an_open_comment(self):
        for language, starts in self.HEALTHY.items():
            for start in starts:
                with self.subTest(language, start=start):
                    lead = {"go": "package a\n", "php": "<?php\n"}.get(language, "")
                    said = str(self.rows(language, f"{lead}{start}\n{self.CODE[language]}\n"))
                    self.assertNotIn("never closed", said)
                    self.assertNotIn("Not explained", said) if language != "css" else None
                    after = str(self.rows(language, f"{lead}{start}\n/* open\n{self.CODE[language]}\n"))
                    self.assertIn("never closed", after)
                    self.assertNotIn("code", after.lower().replace("the code below belongs", ""))

    def test_rare_places_for_a_comment_sign(self):
        for language, code in (("c", "// a \\\n/* b\nint code(void) { return 1; }\n"), ("c", "#if 0\n#error don't use src/*\n#endif\nint code(void) { return 1; }\n"), ("c", "#if 0\nit's in src/*\n#endif\nint code(void) { return 1; }\n"),
                               ("c", "#warning can't find /*\nint code(void) { return 1; }\n"), ("java", 'class Code { String a = """\n  x \\""" /* y\n  """; }\n'), ("csharp", "#region Don't touch /*\nclass Code {}\n#endregion\n"),
                               ("csharp", "#region Files in src/*\nclass Code {}\n#endregion\n"), ("swift", 'let a = #"/*"#\nfunc code() {}\n'), ("typescript", "const r = /`/;\nconst s = `/*`;\nfunction code() {}\n")):
            with self.subTest(language, code=code):
                said = str(self.rows(language, code))
                self.assertNotIn("never closed", said)
                self.assertIn("code", said.lower())
        for language in ("c", "objc"):
            for text in ("int a = 1'000; /* the size,\n thousand ten; */", "#define N 1'000 /* two\n thousand ten; */", "// c \\ \n/* thousand", "#include <sys/*.h>", "// a \\\nthousand();", "int a = 0xFF'FFu; /* it's */", "char a = u8'x'; /* thousand */"):
                with self.subTest(language, text=text):
                    said = str(self.rows(language, text + "\nint code(void) { return 1; }\n"))
                    self.assertNotIn("Not explained", said)
                    self.assertNotIn("thousand", said)
                    self.assertIn("code", said)
            self.assertIn("never closed", str(self.rows(language, "int a = 1'000; /* open\nint hidden;\n")))
        for language, code in (("typescript", "const r = /`/;\n/* open\nfunction hidden() {}\nconst s = `x`;\n"), ("c", "int a;\n/*/\nint hidden;\n"), ("rust", 'const A: &str = "*/";\n/* open\nfn hidden() {}\n'), ("kotlin", "val a = 1\n/*/\nfun hidden() {}\n")):
            with self.subTest(language, code=code):
                said = str(self.rows(language, code))
                self.assertIn("never closed", said)
                self.assertNotIn("hidden", said)

    def test_open_comment_behind_a_long_text(self):
        for language, text in dict(swift='let a = """\nx\n""" /* open\nfunc hidden() { go() }', java='class A { String a = """\nx\n"""; } /* open\nclass Hidden {}', kotlin='val a = """\nx\n""" /* open\nfun hidden() { go() }').items():
            said = str(self.rows(language, text))
            self.assertIn("never closed", said)
            self.assertNotIn("idden", said, language)

    def test_css_open_bracket_in_front_of_the_block(self):
        for text in ("@media (min-width: 1px { a { b: c } }", "a[x { b: c }", "a:not(.b { c: d }", "@supports (display: grid { a { b: c } }"):
            self.assertTrue(any(r[1] == "Review" for r in self.rows("css", text)), text)

    def test_a_line_with_only_a_backslash(self):
        for language in ("c", "objc"):
            for text in ("int a;\n\\\n", "\\\n", "int a;\n  \\ \nint b;\n", 'char *a = "x\\\n\\\ny";\nint b;\n', "// a \\\n\\\nfoo();\nint b;\n"):
                with self.subTest(language, text=text):
                    self.assertNotIn("Not explained", str(self.rows(language, text)))

    def test_sentences_read_well(self):
        def said(language, text):
            return " / ".join(str(r[2]) for r in self.rows(language, text))

        sql = said("sql", "CREATE FUNCTION f() RETURNS int AS $$ SELECT 1 $$ LANGUAGE sql PARALLEL SAFE COST 100 ROWS 5;")
        self.assertNotIn("PARALLEL", sql)
        self.assertIn("this much work for it: 100", sql)
        self.assertIn("this many rows from it: 5", sql)
        self.assertIn("Set x to whether a is true or b is true (both sides are always worked out; if they are numbers, their bits are combined)", said("vbnet", "Module M\nSub F()\n x = a Or b\nEnd Sub\nEnd Module\n"))
        self.assertEqual(said("vbnet", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = p And q Or r And p\nEnd Sub\nEnd Module\n").count("worked out"), 1)
        self.assertIn("vbYesNo combined with vbQuestion", said("vbnet", "Module M\nSub F()\n x = vbYesNo Or vbQuestion\nEnd Sub\nEnd Module\n"))
        own = said("vbnet", "Module M\nSub F(vbFound As Boolean, vbDone As Boolean, vbHidden As Boolean)\n If vbFound And vbDone Then G()\n x = Not vbFound Or vbHidden\n y = vbOther And vbDone\nEnd Sub\nEnd Module\n")
        self.assertNotIn(" bits set", own)
        self.assertNotIn("flipped", own)
        self.assertNotIn("combined with", own)
        self.assertIn("known everywhere", said("typescript", "export {};\ndeclare global { var x: number; }"))
        self.assertIn("known in the whole file", said("typescript", "import a from 'a';\nvar x = 1;"))
        self.assertIn("known everywhere", said("typescript", "var x = 1;"))
        self.assertIn("Set a to a list that can grow, with 1 (it may change later)", said("rust", "fn f() { let mut a = vec![1]; }"))
        numbers = said("llvm", "define void @f(ptr %p) {\n  store x86_fp80 0xKBFFF8000000000000000, ptr %p\n  store fp128 0xL00000000000000004000000000000000, ptr %p\n  store half 0xH3800, ptr %p\n  store x86_fp80 0xK7FFF8000000000000000, ptr %p\n  ret void\n}")
        for number in ("Store -1.0 (80 bits)", "Store 2.0 (128 bits)", "Store 0.5 (16 bits)", "0xK7FFF8000000000000000"):
            self.assertIn(number, numbers)

    def test_what_const_is_about(self):
        def said(code):
            return self.rows("c", "void f(void) { %s }" % code)[-1][2]

        self.assertIn("(it never changes)", said("const int a = 1;"))
        for code in ("const char *a = q;", "const int **a = q;", "const char *a[] = {q};"):
            self.assertNotIn("never changes", said(code), code)
            self.assertIn("only read", said(code), code)
        self.assertIn("something else may change some of", said("int * volatile * a = q;"))
        self.assertIn("(it never changes)", said("int *const a = q;"))
        self.assertNotIn("only read", said("int *const a = q;"))

    def test_signs_that_only_look_like_a_comment(self):
        for language, code in dict(typescript="let a = 'src/*.ts';\nlet b = `/*`;", php="<?php\n$a = glob('x/*');", css="a { background: url(x/*.png); }", kotlin='val a = "a/*"\nval b = 2 // /* c').items():
            self.assertFalse([r for r in self.rows(language, code) if r[1] == "Review"], language)

    def test_ruby_long_chains(self):
        said = self.rows("ruby", "x = a && b && c\ny = a || b || c\n")
        self.assertIn("the first of", said[0][2])
        self.assertIn("that is missing or false, or the last one if none is", said[0][2])
        self.assertIn("neither missing nor false", said[1][2])


PAIRS = (  # code that does something different, or is open to other users of it, and once read the same
    ("vbnet", "Sub F()\n If a > 0 And b > 0 Then\n  c = 1\n End If\nEnd Sub", "Sub F()\n If a > 0 AndAlso b > 0 Then\n  c = 1\n End If\nEnd Sub"),
    ("vbnet", "Sub F()\n x = a Or b\nEnd Sub", "Sub F()\n x = a OrElse b\nEnd Sub"),
    ("vbnet", "Class A\n Public x As Integer\nEnd Class", "Class A\n Private x As Integer\nEnd Class"),
    ("swift", "let a = 1", "var a = 1"),
    ("swift", "class A {\n public let a = 1\n}", "class A {\n private var a = 1\n}"),
    ("swift", "class A {\n func f() {}\n}", "class A {\n static func f() {}\n}"),
    ("swift", "class A {\n public func f() {}\n}", "class A {\n private func f() {}\n}"),
    ("kotlin", "val a = 1", "var a = 1"),
    ("kotlin", "class A {\n val a = 1\n}", "class A {\n private var a = 1\n}"),
    ("kotlin", "class A {\n fun f() {}\n}", "class A {\n private fun f() {}\n}"),
    ("typescript", "const a = 1;", "let a = 1;"),
    ("typescript", "class A { public a = 1; }", "class A { private a = 1; }"),
    ("typescript", "class A { m() { return 1; } }", "class A { static m() { return 1; } }"),
    ("typescript", "class A { public m() { return 1; } }", "class A { private m() { return 1; } }"),
    ("typescript", "class A { a = 1; }", "class A { readonly a = 1; }"),
    ("csharp", "public class A { public int B { get; set; } }", "class A { private int B { get; set; } }"),
    ("csharp", "class A { public int F() { return 1; } }", "class A { private int F() { return 1; } }"),
    ("csharp", "class A { int F() { return 1; } }", "class A { static int F() { return 1; } }"),
    ("csharp", "class A { int x = 1; }", "class A { static int x = 1; }"),
    ("csharp", "class A { int x = 1; }", "class A { readonly int x = 1; }"),
    ("java", "class A { public int x = 1; }", "class A { private int x = 1; }"),
    ("java", "class A { int f() { return 1; } }", "class A { static int f() { return 1; } }"),
    ("java", "class A { int x = 1; }", "class A { static int x = 1; }"),
    ("java", "class A { int x = 1; }", "class A { final int x = 1; }"),
    ("objc", "@interface A : NSObject\n@property (nonatomic) int x;\n@end", "@interface A : NSObject\n@property (atomic) int x;\n@end"),
    ("objc", "@interface A : NSObject\n@property (nonatomic, strong) id x;\n@end", "@interface A : NSObject\n@property (nonatomic, weak) id x;\n@end"),
    ("smali", ".class public LA;\n.super Ljava/lang/Object;\n.method public f()V\n .registers 1\n return-void\n.end method", ".class public LA;\n.super Ljava/lang/Object;\n.method public f()V\n .registers 2\n return-void\n.end method"),
    ("php", "<?php class A { public $a = 1; }", "<?php class A { private $a = 1; }"),
    ("php", "<?php class A { public function f() {} }", "<?php class A { private static function f() {} }"),
    ("dart", "final a = 1;", "var a = 1;"),
    ("dart", "const a = 1;", "final a = 1;"),
    ("dart", "class A { int f() => 1; }", "class A { static int f() => 1; }"),
    ("rust", "fn f() {}", "pub fn f() {}"),
    ("rust", "fn f() { let a = 1; }", "fn f() { let mut a = 1; }"),
    ("rust", "struct A { a: i32 }", "struct A { pub a: i32 }"),
    ("c", "int f(void) { return 1; }", "static int f(void) { return 1; }"),
    ("c", "void f(void) { int a = 1; }", "void f(void) { static int a = 1; }"),
    ("c", "void f(void) { int a = 1; }", "void f(void) { const int a = 1; }"),
    ("c", "void f(void) { int a = 1; }", "void f(void) { volatile int a = 1; }"),
    ("objc", "void f(void) { int a = 1; }", "void f(void) { static int a = 1; }"),
    ("vb6", "Private Sub F()\nEnd Sub", "Public Sub F()\nEnd Sub"),
    ("vb6", "Sub F()\n Dim a As Integer\nEnd Sub", "Sub F()\n Static a As Integer\nEnd Sub"),
    ("vbnet", "Sub F()\n Dim a As Integer = 1\nEnd Sub", "Sub F()\n Static a As Integer = 1\nEnd Sub"),
    ("go", "package a\nvar x = 1", "package a\nconst x = 1"),
    ("powershell", "$a -and $b", "$a -or $b"),
    ("ruby", "x = a && b", "x = a & b"),
    ("java", "class A { void f() { x = a && b; } }", "class A { void f() { x = a & b; } }"),
    ("csharp", "class A { void F() { x = a && b; } }", "class A { void F() { x = a & b; } }"),
    ("swift", "class A { weak var a: B? }", "class A { var a: B? }"),
    ("python", "async def f():\n  async with a as b:\n    pass", "async def f():\n  with a as b:\n    pass"),
    ("cobol", "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n       01 A PIC 9(3).", "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n       01 A PIC 9(3) COMP-3."),
    ("kotlin", "fun f() { val a = 1 }", "fun f() { var a = 1 }"),
    ("kotlin", "fun f() { val a: Int }", "fun f() { var a: Int }"),
    ("kotlin", "class A(val a: Int)", "class A(private var a: Int)"),
    ("kotlin", "class A(val a: Int)", "class A(var a: Int)"),
    ("kotlin", "object A { val a = 1 }", "object A { var a = 1 }"),
    ("typescript", "const {a} = b;", "let {a} = b;"),
    ("swift", "class A {\n var a: Int { return 1 }\n}", "class A {\n private var a: Int { return 1 }\n}"),
    ("swift", "class A {\n var a = 1\n}", "class A {\n private(set) var a = 1\n}"),
    ("swift", "class A {\n unowned var a: B\n}", "class A {\n weak var a: B\n}"),
    ("swift", "private class A {}", "public class A {}"),
    ("kotlin", "private class A", "class A"),
    ("csharp", "public class A {}", "internal class A {}"),
    ("csharp", "class A { public int B { get; set; } }", "class A { public int B { get; private set; } }"),
    ("csharp", "class A { public int B { get; set; } }", "class A { public int B { get; init; } }"),
    ("java", "public class A {}", "class A {}"),
    ("java", "class A { int x; }", "class A { volatile int x; }"),
    ("java", "final class A {}", "class A {}"),
    ("php", "<?php class A { public $a; }", "<?php class A { protected $a; }"),
    ("php", "<?php final class A {}", "<?php class A {}"),
    ("php", "<?php class A { public const X = 1; }", "<?php class A { private const X = 1; }"),
    ("php", "<?php class A { public function __construct(public $a) {} }", "<?php class A { public function __construct(private $a) {} }"),
    ("rust", "pub struct A;", "struct A;"),
    ("rust", "pub const A: i32 = 1;", "const A: i32 = 1;"),
    ("rust", "static A: i32 = 1;", "static mut A: i32 = 1;"),
    ("typescript", "export class A {}", "class A {}"),
    ("typescript", "abstract class A {}", "class A {}"),
    ("vbnet", "Public Class A\nEnd Class", "Friend Class A\nEnd Class"),
    ("vbnet", "Class A\n Public Property X As Integer\nEnd Class", "Class A\n Private Property X As Integer\nEnd Class"),
    ("vbnet", "Class A\n Private x As Integer\nEnd Class", "Class A\n Private ReadOnly x As Integer\nEnd Class"),
    ("vbnet", "Class A\n Public Function F() As Integer\n Return 1\n End Function\nEnd Class", "Class A\n Private Function F() As Integer\n Return 1\n End Function\nEnd Class"),
    ("objc", "void f(void) { int a = 1; }", "void f(void) { const int a = 1; }"),
    ("c", "int a = 1;", "static int a = 1;"),
    ("c", "int a;", "static int a;"),
    ("c", "void f(void) { char *p = q; }", "void f(void) { const char *p = q; }"),
    ("c", "void f(void) { char *p = q; }", "void f(void) { char *const p = q; }"),
    ("powershell", "class A { [int]$x }", "class A { hidden [int]$x }"),
    ("matlab", "classdef A\n properties\n  x\n end\nend", "classdef A\n properties (Access = private)\n  x\n end\nend"),
    ("dart", "final class A {}", "class A {}"),
    ("vb6", "Private x As Integer", "Public x As Integer"),
    ("vb6", "Private Const X = 1", "Public Const X = 1"),
    ("swift", "public class A {}", "open class A {}"),
    ("swift", "class A {\n public var a = 1\n}", "class A {\n open var a = 1\n}"),
    ("c", "void f(void) { int *v = &x; }", "void f(void) { volatile int *v = &x; }"),
    ("c", "void f(void) { int **p = 0; }", "void f(void) { const int **p = 0; }"),
    ("csharp", "class A { protected int a; }", "class A { protected internal int a; }"),
    ("csharp", "class A { private int a; }", "class A { private protected int a; }"),
    ("rust", "pub(crate) struct D;", "pub(in crate::x) struct D;"),
    ("kotlin", "open class A", "class A"),
    ("kotlin", "class A { open fun f() {} }", "class A { fun f() {} }"),
    ("java", "class A { void f() { int[] b = new int[3]; } }", "class A { void f() { final int[] b = new int[3]; } }"),
    ("vbnet", "Class A\n Protected Friend x As Integer\nEnd Class", "Class A\n Friend x As Integer\nEnd Class"),
    ("typescript", "let a: number;", "var a: number;"),
    ("typescript", "function f() { if (b) { let a = 1; } }", "function f() { if (b) { var a = 1; } }"),
    ("typescript", "for (let i = 0; i < 3; i++) { go(i); }", "for (var i = 0; i < 3; i++) { go(i); }"),
    ("typescript", "for (let k of o) { go(k); }", "for (var k of o) { go(k); }"),
    ("typescript", "let h = function () { go(); };", "var h = function () { go(); };"),
    ("llvm", "define void @f(ptr %p) {\n  store x86_fp80 0xK3FFF8000000000000000, ptr %p\n  ret void\n}", "define void @f(ptr %p) {\n  store x86_fp80 0xK3FFF8000000000000001, ptr %p\n  ret void\n}"),
    ("sql", "CREATE FUNCTION f() RETURNS int AS $$ SELECT 1 $$ LANGUAGE sql PARALLEL SAFE;", "CREATE FUNCTION f() RETURNS int AS $$ SELECT 1 $$ LANGUAGE sql PARALLEL RESTRICTED;"),
    ("vbnet", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = p And q Or r\nEnd Sub\nEnd Module", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = p AndAlso q Or r\nEnd Sub\nEnd Module"),
    ("vbnet", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = a And b Or c\nEnd Sub\nEnd Module", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = a AndAlso b Or c\nEnd Sub\nEnd Module"),
    ("vbnet", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = (a Or b) And c\nEnd Sub\nEnd Module", "Module M\nSub F(p As Boolean, q As Boolean, r As Boolean)\n x = (a OrElse b) And c\nEnd Sub\nEnd Module"),
    ("vbnet", "Module M\nSub F()\n x = (a Or b) Or c\nEnd Sub\nEnd Module", "Module M\nSub F()\n x = (a OrElse b) Or c\nEnd Sub\nEnd Module"),
)


class DifferentCode(unittest.TestCase):
    def test_different_code_reads_differently(self):
        def shown(language, code):
            found = analyze_code.analyze(code.encode(), filetypes.LANGUAGES[language], "t")
            self.assertEqual(found["build"]["faults"], [])
            return [(f["name"], f["signature"], [r["body"] for r in f["rows"]]) for f in found["functions"]]

        for language, a, b in PAIRS:
            with self.subTest(language, code=b):
                self.assertNotEqual(shown(language, a), shown(language, b))



class BigNumbers(unittest.TestCase):
    def test_llvm_extended_precision(self):
        found = report("llvm", "define x86_fp80 @f(x86_fp80 %a) {\n  %b = call x86_fp80 @llvm.floor.f80(x86_fp80 %a)\n  ret x86_fp80 %b\n}\n")
        self.assertEqual(*found["build"]["explained"])
        self.assertIn("extended-precision", found["functions"][0]["rows"][0]["body"])

    def test_a_long_chain_of_calls_in_vb_is_read_once(self):
        chain = "a" + "".join(f".M{i}(1)" for i in range(60))
        start = time.time()
        report("vbnet", f"Sub F()\n {chain}\nEnd Sub\n")
        self.assertLess(time.time() - start, 5)


if __name__ == "__main__":
    unittest.main()
