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
"""Objective-C: the tests every language passes, and what is special in Objective-C."""
import unittest

import analyze_code, filetypes, test_sentences
from language_checks import checks

Common = checks(
    "objc", "mm",
    expected={
        "Definitions": ["Use what Foundation/Foundation.h offers", "Define the set of choices TeaKind", "Define the class Shop, based on NSObject",
                        "Each object has owner (NSString), which keeps its own copy", "It offers add:count:, which takes name and count",
                        "The code below belongs to Shop"],
        "Shop.initWithOwner:": ["Set this object to the setup of the class this one is based on. If that gave an object", "Set this object’s _owner to a copy of owner", "Return this object"],
        "Shop.add:count:": ["Stop with an error unless count is greater than 0", "Note in the log: the text \"no room for \" then name"],
        "Shop.sell:handler:": ["Add 2.5 to this object’s total", "Call handler with this object’s total", "Return true"],
        "main": ["Set shop to a new Shop, set up by initWithOwner: with \"Randy\"", "For each name in names", "Call add:count: on shop with name and 3",
                 "Set weakShop to shop, without keeping shop alive", "Try the following steps"],
    },
    links=("main", "Shop.add:count:"),
    good="int f%d(int a) {\n  return a + %d;\n}\n",
    bad="@interface ( {{ ;\n",
    deep=("void f(void) { x = ", "[a b:", "1", "]", "; }", "if (a) {\n"),
    shapes=test_sentences.CALLS + test_sentences.SUMS + test_sentences.PARTS + test_sentences.SIGNS + [
        (1, 14, [14], "(long){}"), (1, 14, [14], "&{}"), (1, 14, [14], "!{}"), (2, 20, [20, 0], "[{} m:{}]"), (1, 20, [20], "[{} m]"),
        (3, 20, [20, 0, 0], "[{} m:{} n:{}]"), (2, 20, [0, 0], "@[{}, {}]"), (2, 20, [0, 0], "@{{@\"u\": {}, @\"v\": {}}}"),
        (2, 20, [0, 0], "[NSString stringWithFormat:@\"%@-%@\", {}, {}]"), (2, 20, [20, 0], "[{} isEqual:{}]"), (2, 2, [3, 2], "{} ?: {}")],
    around=("void t(void) {", "x = {};", "}"),
)


def report(code):
    found = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["objc"], "t")
    assert found["build"]["faults"] == [], found["build"]["faults"]
    return found


def said(code):
    """The sentences for the steps inside a method."""
    rows = [x["body"] for f in report("@implementation T\n- (void)run {\n" + code + "\n}\n@end\n")["functions"] if f["name"] == "T.run" for x in f["rows"]]
    return rows


class ObjectiveC(unittest.TestCase):
    def check(self, code, *wanted):
        self.assertEqual(said(code), list(wanted), code)

    def test_each_value_belongs_to_its_part_of_the_name(self):
        self.check("[obj doThis:a with:b];", "Call doThis:with: on obj with a and b")
        self.check("[a b:[c d:e] f:g];", "Call b:f: on a with (the result of calling d: on c with e) and g")
        self.check("[a b:[c d:e f:g]];", "Call b: on a with the result of calling d:f: on c with e and g")

    def test_making_objects(self):
        self.check("a = [[Foo alloc] init]; b = [Foo new]; c = [[Foo alloc] initWithA:1];",
                   "Set a to a new Foo", "Set b to a new Foo", "Set c to a new Foo, set up by initWithA: with 1")

    def test_super_and_self(self):
        self.check("[super viewDidLoad]; self.x = _y;", "Call viewDidLoad on this object, using the version in the class this one is based on", "Set this object’s x to _y")

    def test_values_in_a_text(self):
        self.check('s = [NSString stringWithFormat:@"%@ has %d", a, n];', 'Set s to the text a then " has " then n')
        self.check('s = [NSString stringWithFormat:@"%.2f", a];', 'Set s to "%.2f" filled in with a')
        self.check('s = [NSString stringWithFormat:@"%d", n];', "Set s to n as text")

    def test_negated_tests(self):
        self.check("if (![a isEqualToString:b]) return;", "If a does not have the same value as b", "Leave this function")
        self.check("x = ![o respondsToSelector:@selector(go)];", "Set x to whether o cannot respond to the message called go")
        self.check("if (![self isReady]) return;", "If the result of calling isReady on this object is not true", "Leave this function")

    def test_literals(self):
        self.check('a = @[]; b = @{@"k": @1}; c = d[@"k"]; e = @YES; f = nil;',
                   "Set a to an empty list", 'Set b to a group with "k" set to 1', 'Set c to the entry at "k" in d', "Set e to true", "Set f to nothing (null)")

    def test_blocks_get_rows_of_their_own(self):
        self.check("dispatch_async(dispatch_get_main_queue(), ^{ [self go]; });",
                   "Run this on the main thread, without waiting here: a function, shown below", "The function used here", "Call go on this object")
        self.check("dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(2 * NSEC_PER_SEC)), q, work);", "After 2 seconds, run this on q: work")

    def test_weak_and_block_names(self):
        self.check("__weak typeof(self) me = self;", "Set me to this object, without keeping this object alive")
        self.check("__block int k = 0;", "Set k to 0. The small functions written here can change k")

    def test_bridges_say_who_releases(self):
        self.check("a = (__bridge CFStringRef)s;", "Set a to s converted to CFStringRef")
        self.check("a = (__bridge_retained CFStringRef)s;", "Set a to s converted to CFStringRef, which must then be released by hand")

    def test_flipped_bits_stay_with_their_value(self):
        self.check("a &= ~mask;", "Set a to the bits set in both a and (mask with every bit flipped)")

    def test_words_for_the_compiler(self):
        found = report("NS_ASSUME_NONNULL_BEGIN\ntypedef NS_OPTIONS(NSUInteger, Side) { SideA = 1, SideB = 2 };\n"
                       "@interface T : NSObject\n- (instancetype)init NS_UNAVAILABLE;\n@end\nNS_ASSUME_NONNULL_END\n")
        rows = [x["body"] for f in found["functions"] for x in f["rows"]]
        self.assertIn("Define the set of choices Side", rows)
        self.assertIn("Several of these choices can be combined", rows)
        self.assertIn("It offers the function init. It gives an object of this class. Code may not use init", rows)
        self.assertEqual(*found["build"]["explained"])

    def test_classes_show_their_fields(self):
        found = report("@interface T : B\n@property int a;\n@end\n@implementation T\n- (void)go { [self stop]; }\n- (void)stop {}\n@end\n")
        self.assertEqual([(c["name"], c["bases"], [f["name"] for f in c["fields"]]) for c in found["classes"]], [("T", ["B"], ["a"])])
        go = next(f for f in found["functions"] if f["name"] == "T.go")
        self.assertIn("T.stop", [n for c in go["calls"] for n in c["wanted"]])

    def test_a_macro_that_hides_the_meaning_is_not_guessed(self):
        rows = said("SEL s = SD_SEL_SPI(deviceInfoForKey:);")
        self.assertEqual(len([r for r in rows if r.startswith("Not explained")]), 1, rows)

    def test_a_switch_between_two_method_heads_is_not_guessed(self):
        found = report("@implementation T\n#if A\n- (void)one\n#else\n- (void)two\n#endif\n{\n  x = 1;\n}\n@end\n")
        rows = [x["body"] for f in found["functions"] for x in f["rows"]]
        self.assertTrue(any(r.startswith("Not explained") and "two" in r or r.startswith("Not explained") and "one" in r for r in rows), rows)

    def rows(self, code):
        return [x["body"] for f in report(code)["functions"] for x in f["rows"]]

    def test_outlets_keep_their_type(self):
        rows = self.rows("@interface T : NSObject\n@property (unsafe_unretained) IBOutlet NSWindow * window;\n@property IBOutlet UILabel *label;\n"
                         "@property (nonatomic) IBInspectable CGFloat r;\n@end\n")
        self.assertIn("Each object has window (NSWindow), protected when several threads use it at once, connected to a part of the screen", rows)
        self.assertIn("Each object has label (UILabel), protected when several threads use it at once, connected to a part of the screen", rows)
        self.assertIn("Each object has r (CGFloat), which can be set in the screen designer", rows)

    def test_attributes_do_not_spoil_the_rest_of_a_class(self):
        rows = self.rows('DD_SENDABLE\n@interface T : NSObject\n- (void)a:(int)x\n__attribute__((deprecated("use (b)")));\n'
                         '@property (nonatomic, readonly) NSString *name __attribute__((deprecated("no")));\n- (void)b;\n@end\n')
        self.assertIn("It offers a:, which takes x. a: is outdated and should not be used", rows)
        self.assertIn("Each object has name (NSString), which can only be read. name is outdated and should not be used", rows)
        self.assertIn("It offers the function b", rows)
        self.assertFalse([r for r in rows if r.startswith(("Call", "Not explained"))], rows)

    def test_a_declaration_never_reads_as_a_call(self):
        rows = self.rows("void f(void) {\n  x(a,\n@property (nonatomic) int b);\n}\n")
        self.assertFalse([r for r in rows if r.startswith("Call")], rows)

    def test_type_arguments_on_a_receiver(self):
        self.check("a = [Mock<Thing *> make];", "Set a to the result of calling make on Mock")

    def test_unread_code_makes_the_whole_step_unexplained(self):
        rows = said("x = f(a, .b c);")
        self.assertTrue(rows and all(r.startswith("Not explained") for r in rows), rows)

    def test_macros_that_open_a_body_are_not_guessed(self):
        for code in ("EXPMatcherImplementationBegin(beNil, (void)) {\n  match(^BOOL{ return actual == nil; });\n}\nEXPMatcherImplementationEnd\n",
                     "EXPMatcherInterface(beNil, (void));\n"):
            found = report(code)
            rows = [x["body"] for f in found["functions"] for x in f["rows"]]
            self.assertTrue(rows and all(r.startswith("Not explained") for r in rows), rows)
            self.assertEqual(found["build"]["explained"][0], 0)

    def test_what_stands_in_a_spec_is_read(self):
        rows = self.rows("SpecBegin(Thing) {\n  describe(@\"x\", ^{ });\n}\nSpecEnd\n")
        self.assertEqual([r for r in rows if not r.startswith("Not explained")],
                         ["Call describe with \"x\" and (a function that does nothing)", ], rows)
        self.assertEqual(len([r for r in rows if r.startswith("Not explained")]), 2, rows)

    def test_methods_in_a_spec_are_read(self):
        rows = self.rows("SpecBegin(Thing) {\n  int count;\n}\n- (void)setUp {\n  count = 1;\n}\nSpecEnd\n")
        self.assertIn("Define the function setUp", rows)
        self.assertIn("Set count to 1", rows)

    def test_one_line_methods_and_shortcuts_are_still_read(self):
        rows = self.rows("#define TWICE() a(); b()\n@implementation T\n- (M * (^)(int x))by { X(); }\n@end\n")
        self.assertIn("Call X", rows)
        self.assertFalse([r for r in rows if r.startswith("Not explained")], rows)

    def test_a_value_or_else_as_a_step(self):
        self.check("a ?: b;", "Work out a or, if that is zero or nothing, b")

    def test_each_protocol_on_its_own(self):
        rows = self.rows("@interface T : NSObject <A, B>\n@end\n")
        self.assertIn("It offers what A asks for", rows)
        self.assertIn("It offers what B asks for", rows)


if __name__ == "__main__":
    unittest.main()
