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
"""LLVM IR: the everyday file, what is shared by every language, and what is special or easy to get wrong in LLVM IR.

The shared "different code reads differently" test builds expressions out of bare names, which LLVM IR cannot hold, so
test_different_instructions_read_differently below does that work for instructions."""
import unittest

import analyze_code, filetypes
from language_checks import checks

EXPECTED = {
    "Definitions": [
        'This was made from the source file "shop.c"', 'It is meant for the system "x86_64-pc-linux-gnu"',
        "The type %struct.item is a record with these fields, numbered from 0: 0: an address, 1: a whole number of 32 bits and 2: a double-precision number",
        "@total is the address of a place in memory for a whole number of 32 bits, starting as 0. Only code in this file can use it",
        "@prices is the address of a value that never changes: the list 2.5, 4.0 and 1.25",
        "The function printf is defined elsewhere. It takes an address and any number of further values and gives back a whole number of 32 bits",
    ],
    "make_item": ["Set %item to new memory, as many bytes as 24", "Store %name at %item", "Return %item"],
    "stock_value": [
        "Set %any to whether %n is greater than 0", "If %any is true: continue at the part called loop. Otherwise: continue at the part called done",
        "Set %i to a value that depends on where the program came from: 0 if it came from entry and %next if it came from loop",
        "Set %count to the value stored at %slot, read as a whole number of 32 bits", "Set %new.sum to %sum plus %count (not valid if it does not fit as a signed number)",
        "If %more is true: go back to the part called loop. Otherwise: continue at the part called done",
    ],
    "price_of": ["Choose where to continue by the value of %kind. If no case matches: continue at the part called unknown", "For the value 1, continue at known",
                 "Set %price to the value stored at %place, read as a double-precision number", "Set %more to %price times 1.19", "Return 0.0"],
    "main": ['Set %item to the result of calling make_item with @.name (the text "Tea") and 7', 'Print "Nothing to do.", and set %a to what it gives back',
             "Set %code to 1 if %empty is true, otherwise 0", "Give back the memory of %item"],
}

Common = checks("llvm", "ll", expected=EXPECTED, links=("main", "make_item"), good="define i32 @f%d(i32 %%a) {\n  %%b = add i32 %%a, %d\n  ret i32 %%b\n}\n",
                bad="define ( {{ ;;\n", deep=("@x = global i32 ", "add (i32 ", "1", ", i32 1)", "\n", "define void @f() {\n"))


def report(code):
    found = analyze_code.analyze(code.encode(), filetypes.LANGUAGES["llvm"], "t")
    assert not found["build"]["faults"], found["build"]["faults"]
    return found


def rows(line):
    """The sentences for one instruction inside a function."""
    found = report("define void @f() {\n  " + line + "\n}\n")
    return [r["body"] for f in found["functions"] if f["name"] == "f" for r in f["rows"]][1:]


class Llvm(unittest.TestCase):
    def say(self, line, sentence):
        self.assertEqual(rows(line), [sentence])

    def not_explained(self, line):
        said = rows(line)
        self.assertEqual(len(said), 1, said)
        self.assertTrue(said[0].startswith("Not explained: "), said)

    def test_old_and_new_pointers(self):
        for line in ("%x = load i32, ptr %p", "%x = load i32, i32* %p, align 4", "%x = load i32* %p"):
            self.say(line, "Set %x to the value stored at %p, read as a whole number of 32 bits")

    def test_a_store_names_the_value_first(self):
        self.say("store ptr %a, ptr %b", "Store %a at %b")

    def test_address_only_works_out_a_place(self):
        self.say("%x = getelementptr i8, ptr %p, i64 1", "Set %x to the address one byte after %p")
        self.say("%x = getelementptr inbounds i32, ptr %p, i64 %i", "Set %x to the address %i places after %p, each place the size of a whole number of 32 bits (not valid if it leaves the block of memory it starts in)")

    def test_both_promises(self):
        self.say("%x = add nuw nsw i32 %a, 1", "Set %x to %a plus 1 (not valid if it does not fit, signed or not)")

    def test_signed_and_unsigned(self):
        self.say("%x = sdiv i32 %a, %b", "Set %x to %a divided by %b, dropping the remainder")
        self.say("%x = udiv i32 %a, %b", "Set %x to %a divided by %b, dropping the remainder, counting both as never negative")
        self.say("%x = icmp ult i32 %a, %b", "Set %x to whether %a is less than %b, counting both as never negative")

    def test_negations(self):
        self.say("%x = xor i1 %c, true", "Set %x to not (%c)")
        self.say("%x = xor i32 %c, -1", "Set %x to %c with every bit flipped")
        self.say("%x = sub i32 0, %c", "Set %x to negative %c")

    def test_unordered_comparison(self):
        self.say("%x = fcmp une double %a, %b", "Set %x to whether %a is not equal to %b, or either is not a number")
        self.say("%x = fcmp one double %a, %b", "Set %x to whether %a and %b are numbers that differ")

    def test_copy_goes_from_the_second_to_the_first(self):
        self.say("call void @llvm.memcpy.p0.p0.i64(ptr %to, ptr %from, i64 8, i1 false)", "Copy 8 bytes from %from to %to")

    def test_a_function_of_the_file_is_not_the_library_one(self):
        found = report('define void @free(ptr %p) {\n  ret void\n}\ndefine void @f(ptr %p) {\n  call void @free(ptr %p)\n  ret void\n}\n')
        self.assertIn("Call free with %p", [r["body"] for f in found["functions"] for r in f["rows"]])

    def test_old_text_address(self):
        found = report('@s = private constant [3 x i8] c"hi\\00"\ndefine void @f() {\n  %r = call i32 @puts(i8* getelementptr inbounds ([3 x i8]* @s, i32 0, i32 0))\n  ret void\n}\n')
        self.assertIn('Print "hi", and set %r to what it gives back', [r["body"] for f in found["functions"] for r in f["rows"]])

    def test_test_comments_are_not_code(self):
        self.assertEqual(rows("; CHECK: store i32 1, ptr %p"), [])

    def test_unknown_instruction_is_not_guessed(self):
        self.not_explained("%x = frobnicate i32 %a")
        self.not_explained("%x = add i32 %a, %b surprise")
        self.not_explained("store i32 %a ptr %p")
        self.not_explained("%x = icmp like i32 %a, %b")
        self.not_explained("br label")

    def test_one_bad_line_then_read_again(self):
        said = rows("%x = add i32 %a,\n  ret void")
        self.assertEqual(said[-1], "Leave this function")

    def test_records_have_fields(self):
        found = report("%struct.p = type { i32, ptr }\n")
        self.assertEqual([(c["name"], [f["name"] for f in c["fields"]]) for c in found["classes"]], [("struct.p", ["0", "1"])])

    def test_heads_over_several_lines(self):
        for head in ("define i64 @f()\npersonality i64 (i32)* @p {", "define i64 @f() #1\n  !kernel_arg_type !3\n  !kernel_arg_type_qual !4 {",
                     "define i64 @f(\n  target(\"spirv.Pipe\", 0) %a,\n  i32 %b) {"):
            found = report(head + "\nentry:\n  ret i64 0\n}\n")
            said = [r["body"] for f in found["functions"] for r in f["rows"]]
            self.assertEqual(said[-2:], ["The part below is called entry", "Return 0"], head)
            self.assertEqual((found["issues"], found["build"]["explained"][0]), ([], found["build"]["explained"][1]), head)

    def test_values_split_over_lines(self):
        self.say("store <2 x i8> <\n    i8 1,\n    i8 2\n  >, ptr %p", "Store (the group 1 and 2) at %p")

    def test_byte_types(self):
        self.say("%b = load b16, ptr %p", "Set %b to the value stored at %p, read as 16 bits of raw memory data")
        self.say("%i = bitcast b64 %b to ptr", "Set %i to the bits of %b, read as an address")

    def test_group_number_after_an_outside_value(self):
        found = report("@g = external global ptr #2\n")
        self.assertEqual(found["build"]["explained"], [1, 1])

    def test_a_global_without_its_keyword_is_not_guessed(self):
        found = report("@u = %union.Foo { 0.0 }\n")
        self.assertEqual([r["tag"] for f in found["functions"] for r in f["rows"]], ["Review"])

    def test_label_and_instruction_on_one_line(self):
        found = report("define void @f() {\nentry: ret void\n4: br label %entry\n}\n")
        self.assertEqual([r["body"] for f in found["functions"] for r in f["rows"]][1:],
                         ["The part below is called entry", "Leave this function", "The part below is called 4", "Go back to the part called entry"])
        self.assertEqual(found["build"]["explained"], [3, 3])

    def test_hexadecimal_whole_numbers(self):
        self.say("%x = add i16 u0x8000, s0x8000", "Set %x to 32768 plus -32768")
        self.say("%x = add i16 s0x0001, u0x0", "Set %x to -1 plus 0")
        self.say("%x = alloca [ u0xa x i32 ], align u0x4", "Set %x to the address of new room for a list of 10 values, each a whole number of 32 bits")

    def test_different_instructions_read_differently(self):
        lines = [f"%x = {op} {flag} i32 %a, %b" for op in ("add", "sub", "mul", "shl") for flag in ("", "nsw", "nuw", "nuw nsw")]
        lines += [f"%x = {op} i32 %a, %b" for op in ("udiv", "sdiv", "urem", "srem", "lshr", "ashr", "and", "or", "xor")]
        lines += [f"%x = {op} i32 %b, %a" for op in ("sub", "sdiv", "shl")]
        lines += [f"%x = icmp {c} i32 %a, %b" for c in "eq ne ugt uge ult ule sgt sge slt sle".split()]
        lines += [f"%x = fcmp {c} float %a, %b" for c in "false oeq ogt oge olt ole one ord ueq ugt uge ult ule une uno true".split()]
        lines += [f"%x = {op} i32 %a to i64" for op in ("trunc", "zext", "sext", "bitcast", "inttoptr", "uitofp", "sitofp", "fptoui", "fptosi")]
        lines += [f"%x = atomicrmw {op} ptr %p, i32 %a seq_cst" for op in "xchg add sub and nand or xor max min umax umin uinc_wrap udec_wrap usub_cond usub_sat".split()]
        lines += [f"{t}call void @g()" for t in ("", "tail ", "musttail ", "notail ")]
        said = {}
        for line in lines:
            text = " ".join(rows(line))
            self.assertNotIn("Not explained", text, line)
            said.setdefault(text, []).append(line)
        # Whole numbers (icmp) and numbers with decimals (fcmp) are told apart where the values were made: oeq reads as eq does.
        self.assertEqual({s: c for s, c in said.items() if len(c) > 1 and {x.split()[2] for x in c} != {"icmp", "fcmp"}}, {})


if __name__ == "__main__":
    unittest.main()
