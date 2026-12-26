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
"""WebAssembly: the tests every language passes, what is special about the stack, and compiled files."""
import json, random, re, struct, unittest

import analyze_code, filetypes
from language_checks import checks
from rules import wasm, wasm_decode

Common = checks(
    "wasm", "wat",
    expected={
        "Definitions": ["Take in the function log from \"console\": it is called \"log\" there",
                        "Set up memory of one page of 65536 bytes, which can grow to at most 4 pages", "The fixed value tax is 19",
                        "The value total is shared by the whole program, can be changed and starts as 0",
                        "When the program is loaded, put the text \"Receipt\" into memory at 0", "When the program is loaded, run setup first"],
        "price": ["Return the 4 bytes of memory at (item times 4) plus 64"],
        "with_tax": ["Return net plus ((net times the shared value tax) divided by 100, dropping the remainder)"],
        "sum": ["If i is at least count, leave the part called done", "Add the result of calling price with i to sum", "Start the next round of the loop next", "Return sum"],
        "sell": ["If count equals 0", "Call log with 16 and 8", "Set amount to the result of calling sum with count", "Set the shared value total to the shared value total plus amount"],
        "setup": ["The program starts here", "If i is less than 10, counting both as never negative, start the next round of the loop fill"],
        "kind": ["Choose where to go by the number code", "For the value 0: leave the part called tea", "For any other value: leave the part called other"],
    },
    links=("sum", "price"),
    good="(func $f%d (param i32) (result i32)\n  local.get 0\n  i32.const %d\n  i32.add)\n",
    bad=") (zzz) \"\n",
    deep=("(func (result i32) ", "(i32.eqz ", "(i32.const 1)", ")", ")", "block\n"),
)


def read(data):
    return analyze_code.analyze(data if isinstance(data, bytes) else data.encode(), filetypes.LANGUAGES["wasm"], "t")


def rows(body, head="(param $a i32) (param $b i32) (param $c i32) (result i32)"):
    """The sentences for this body of one function."""
    r = read(f"(module\n(global $g (mut i32) (i32.const 0))\n(func $two (param i32 i32) (result i32) local.get 0)\n(func $none)\n(func $t {head}\n{body}\n))\n")
    assert not r["build"]["faults"] and not r["issues"], (r["build"]["faults"], r["issues"])
    return [x["body"] for f in r["functions"] if f["name"] == "t" for x in f["rows"]]


def num(n):
    """A number as compiled files write it."""
    out = bytearray()
    while n > 0x7F:
        out.append(n & 0x7F | 0x80)
        n >>= 7
    return bytes(out + bytes([n]))


def vector(*items):
    return num(len(items)) + b"".join(items)


def section(kind, body):
    return bytes([kind]) + num(len(body)) + body


def text(s):
    return num(len(s)) + s.encode()


def compiled(*bodies, names=True):
    """A compiled file with functions of the shape (i32, i32) -> i32."""
    parts = [b"\0asm\x01\0\0\0", section(1, vector(b"\x60\x02\x7f\x7f\x01\x7f")), section(3, vector(*[b"\0"] * len(bodies))),
             section(5, vector(b"\0\x01")), section(7, vector(text("go") + b"\0\0")),
             section(10, vector(*[num(len(b) + 2) + b"\0" + b + b"\x0b" for b in bodies]))]
    if names:
        parts.append(section(0, text("name") + section(1, vector(num(0) + text("add"))) + section(2, vector(num(0) + vector(num(0) + text("x"), num(1) + text("y"))))))
    return b"".join(parts)


ADD = b"\x20\x00\x20\x01\x6a"  # local.get 0, local.get 1, i32.add


class Wasm(unittest.TestCase):
    def test_a_whole_step_from_several_instructions(self):
        self.assertEqual(rows("local.get $a local.get $b i32.add local.set $c local.get $c"), ["Set c to a plus b", "Return c"])

    def test_folded_and_flat_read_the_same(self):
        self.assertEqual(rows("(i32.sub (local.get $a) (i32.const 1))"), rows("local.get $a i32.const 1 i32.sub"))

    def test_negative_constants(self):
        self.assertEqual(rows("local.get $a i32.const -1 i32.add"), ["Return a minus 1"])
        self.assertEqual(rows("local.get $a i32.const -4096 i32.gt_u"), ["Return 1 if a is greater than 4294963200, counting both as never negative, otherwise 0"])

    def test_order_of_values(self):
        self.assertEqual(rows("local.get $a local.get $b i32.sub"), ["Return a minus b"])
        self.assertEqual(rows("local.get $b local.get $a i32.sub"), ["Return b minus a"])

    def test_a_value_read_before_a_change_is_kept(self):
        self.assertEqual(rows("local.get $a\ni32.const 5\nlocal.set $a\nlocal.get $a\ni32.add"),
                         ["Keep a as kept value 1", "Set a to 5", "Return kept value 1 plus a"])
        self.assertEqual(rows("global.get $g\ncall $none\nglobal.get $g\ni32.add"),
                         ["Keep the shared value g as kept value 1", "Call none", "Return kept value 1 plus the shared value g"])

    def test_two_calls_keep_their_order(self):
        found = rows("(i32.add (call $two (local.get $a) (i32.const 1)) (call $two (local.get $b) (i32.const 2)))")
        self.assertEqual(found, ["Keep the result of calling two with a and 1 as kept value 1", "Return kept value 1 plus (the result of calling two with b and 2)"])

    def test_signed_and_unsigned(self):
        self.assertEqual(rows("(i32.lt_s (local.get $a) (local.get $b))"), ["Return 1 if a is less than b, otherwise 0"])
        self.assertEqual(rows("(i32.lt_u (local.get $a) (local.get $b))"), ["Return 1 if a is less than b, counting both as never negative, otherwise 0"])

    def test_not_of_a_test(self):
        self.assertIn("If a is at least b", rows("(if (i32.eqz (i32.lt_s (local.get $a) (local.get $b))) (then (call $none)))\nlocal.get $c"))
        self.assertIn("If a is not equal to 0", rows("(if (local.get $a) (then (call $none)))\nlocal.get $c"))

    def test_brackets(self):
        self.assertNotEqual(rows("(i32.mul (i32.add (local.get $a) (local.get $b)) (local.get $c))"),
                            rows("(i32.add (local.get $a) (i32.mul (local.get $b) (local.get $c)))"))

    def test_branch_to_a_loop_and_out_of_a_block(self):
        found = rows("block $out\nloop $again\nlocal.get $a\nbr_if $out\nbr $again\nend\nend\nlocal.get $a")
        self.assertIn("If a is not equal to 0, leave the part called out", found)
        self.assertIn("Start the next round of the loop again", found)

    def test_memory_offsets_and_widths(self):
        self.assertEqual(rows("(i32.store8 offset=3 (local.get $a) (local.get $b))\nlocal.get $c")[0], "Set the byte of memory at a plus 3 to the lowest byte of b")
        self.assertEqual(rows("(i32.load16_s (local.get $a))"), ["Return the 2 bytes of memory at a, as a signed number"])

    def test_a_result_that_is_dropped(self):
        self.assertEqual(rows("(drop (call $two (local.get $a) (local.get $b)))\nlocal.get $c")[0], "Call two with a and b, throwing away the result")

    def test_select(self):
        self.assertEqual(rows("(select (local.get $a) (local.get $b) (local.get $c))"), ["Return a if c is not equal to 0, otherwise b"])

    def test_the_text_of_a_block_is_not_the_functions_result(self):
        self.assertEqual(rows("block (result i32)\nlocal.get $a\nend\ndrop", head="(param $a i32)")[-1], "Throw away what the part that begins on line 6 handed on")

    def test_unknown_instruction_is_not_guessed(self):
        found = rows("local.get $a\ni32.frobnicate\nlocal.get $b")
        self.assertIn("Not explained: “i32.frobnicate”", found)
        self.assertNotIn("frobnicate", " ".join(f for f in found if not f.startswith("Not explained")))

    def test_an_empty_stack_is_not_filled_in(self):
        found = rows("local.get $a\ni32.add")
        self.assertIn("Not explained: “local.get $a i32.add”", found)
        self.assertFalse([f for f in found if "plus" in f])

    def test_a_script_line_is_not_explained(self):
        r = read('(module (func $f))\n(assert_return (invoke "f"))\n')
        self.assertIn("Not explained: “(assert_return (invoke \"f\"))”", [x["body"] for f in r["functions"] for x in f["rows"]])

    def test_different_code_reads_differently(self):
        ops = [f"i32.{n}" for n in "add sub mul div_s div_u rem_s rem_u and or xor shl shr_s shr_u rotl rotr eq ne lt_s lt_u gt_s gt_u le_s le_u ge_s ge_u".split()]
        one = [f"i32.{n}" for n in "eqz clz ctz popcnt extend8_s extend16_s load load8_s load8_u load16_s load16_u".split()]
        leaf = ["(local.get $a)", "(local.get $b)", "(i32.const 7)", "(global.get $g)"]
        draw = random.Random(3)

        def make(depth):
            if not depth or draw.random() < 0.3:
                return draw.choice(leaf)
            kind = draw.randrange(4)
            if kind == 0:
                return f"({draw.choice(one)} {make(depth - 1)})"
            if kind == 1:
                return f"(call $two {make(depth - 1)} {make(depth - 1)})"
            if kind == 2:
                return f"(select {make(depth - 1)} {make(depth - 1)} {make(depth - 1)})"
            return f"({draw.choice(ops)} {make(depth - 1)} {make(depth - 1)})"

        codes = list(dict.fromkeys([f"({o} {leaf[0]} {leaf[1]})" for o in ops] + [f"({o} {leaf[0]})" for o in one] + [make(3) for _ in range(1500)]))
        source = "(global $g (mut i32) (i32.const 0))\n(func $two (param i32 i32) (result i32) local.get 0)\n(func $t (param $a i32) (param $b i32)\n"
        source += "".join(f"(local.set $a {c})\n" for c in codes) + ")\n"
        r = read(source)
        said = {}
        for x in next(f for f in r["functions"] if f["name"] == "t")["rows"]:
            said[x["line"]] = said.get(x["line"], "") + x["body"].replace("\n", " ") + "\n"
        seen = {}
        for at, code in enumerate(codes, 4):
            sentence = said[at]
            # the numbers of kept values differ by themselves: compare without them
            seen.setdefault(re.sub(r"kept value \d+", "kept value", sentence), []).append(code)
        self.assertEqual({s: c for s, c in seen.items() if len(c) > 1}, {})


TYPES = """(module
(type $point (struct (field $x i32) (field $y (mut i8))))
(type $list (array (mut i32)))
(rec (type $node (sub (struct (field (ref null $node))))) (type $leaf (sub final $node (struct (field (ref null $node))))))
(data $d "abcd")
(func $t (param $p (ref null $point)) (param $l (ref null $list)) (param $r anyref) (param $a i32)
%s
))
"""


def kept(body):
    r = read(TYPES % body)
    assert not r["build"]["faults"] and not r["issues"], (r["build"]["faults"], r["issues"])
    return [x["body"] for f in r["functions"] if f["name"] == "t" for x in f["rows"]]


class Records(unittest.TestCase):
    def test_types(self):
        r = read(TYPES % "")
        self.assertEqual([x["body"] for f in r["functions"] if f["name"] == "Definitions" for x in f["rows"]][:6], [
            "Describe a kind of record, called point, with the fields x (a whole number) and y (a whole number of one byte, can be changed)",
            "Describe a kind of list, called list: each entry is a whole number that can be changed",
            "The kinds described from here to line 4 may refer to each other",
            "Describe a kind of record, called node, with the fields field number 0 (a reference of the kind node)",
            "Describe a kind of record, called leaf, with the fields field number 0 (a reference of the kind node)",
            "The kind leaf builds on the kind node"])

    def test_records(self):
        self.assertEqual(kept("(local.set $a (struct.get $point $x (local.get $p)))"), ["Set a to p’s x"])
        self.assertEqual(kept("(local.set $a (struct.get_u $point $y (local.get $p)))"), ["Set a to p’s y, as a number that is never negative"])
        self.assertEqual(kept("(struct.set $point 1 (local.get $p) (local.get $a))"), ["Set p’s y to the lowest byte of a"])
        self.assertEqual(kept("(local.set $p (struct.new $point (local.get $a) (i32.const 2)))"), ["Set p to a new point holding x set to a and y set to 2"])
        self.assertEqual(kept("(local.set $p (struct.new_default $point))"), ["Set p to a new point with every field empty (0 or nothing)"])

    def test_lists(self):
        self.assertEqual(kept("(local.set $l (array.new $list (i32.const 7) (local.get $a)))"), ["Set l to a new list with a entries, each holding 7"])
        self.assertEqual(kept("(local.set $l (array.new_fixed $list 2 (local.get $a) (i32.const 2)))"), ["Set l to a new list holding a and 2"])
        self.assertEqual(kept("(local.set $l (array.new_data $list $d (i32.const 0) (i32.const 4)))"), ["Set l to a new list with 4 entries read from the stored data d, starting at byte 0"])
        self.assertEqual(kept("(array.set $list (local.get $l) (i32.const 0) (local.get $a))"), ["Set item 0 of l to a"])
        self.assertEqual(kept("(local.set $a (array.len (local.get $l)))"), ["Set a to the number of items in l"])
        self.assertEqual(kept("(array.copy $list $list (local.get $l) (i32.const 0) (local.get $l) (i32.const 1) (local.get $a))"), ["Copy a entries of l, from 1 on, into l at 0"])

    def test_references(self):
        self.assertEqual(kept("(local.set $r (ref.i31 (local.get $a)))"), ["Set r to a small reference holding the lowest 31 bits of a"])
        self.assertEqual(kept("(local.set $a (i31.get_s (ref.cast (ref i31) (local.get $r))))"),
                         ["Set a to the number held in (r, stopping the program unless r is a kind of small number held as a reference), as a signed number"])
        self.assertEqual(kept("(local.set $a (ref.test (ref null $point) (local.get $r)))"), ["Set a to 1 if r is missing or is a kind of point, otherwise 0"])
        self.assertIn("If r is not a kind of point, leave the part called out, handing on r", kept("(block $out (result anyref) (br_on_cast_fail $out anyref (ref $point) (local.get $r))) (drop)"))

    def test_compiled_records(self):
        types = vector(b"\x5f\x01\x7f\x01", b"\x5e\x78\x00", b"\x4e\x01\x50\x00\x5f\x00", b"\x60\x00\x00")
        body = b"\x00\xfb\x01\x00\x1a\x0b"  # struct.new_default 0, drop
        r = read(b"\0asm\x01\0\0\0" + section(1, types) + section(3, vector(b"\x03")) + section(10, vector(num(len(body)) + body)))
        self.assertEqual((r["issues"], r["build"]["faults"]), ([], []))
        self.assertIn("  (rec", r["code"])
        self.assertEqual(r["build"]["explained"][0], r["build"]["explained"][1])
        self.assertIn("Throw away a new type number 0 with every field empty (0 or nothing)", [x["body"] for f in r["functions"] for x in f["rows"]])

    def test_an_unexplained_step_says_nothing_about_what_it_used(self):
        found = kept("(local.set $a (struct.frob $point 0 (local.get $p)))")
        self.assertFalse([f for f in found if "Throw away" in f or "Keep" in f], found)
        self.assertTrue(found[0].startswith("Not explained"), found)


class Compiled(unittest.TestCase):
    def test_decoded_and_explained(self):
        r = read(compiled(ADD))
        self.assertEqual((r["issues"], r["build"]["faults"]), ([], []))
        self.assertEqual(r["code"][0], wasm_decode.MARK)
        self.assertIn("    local.get $x", r["code"])
        f = next(f for f in r["functions"] if f["name"] == "add")
        self.assertEqual([x["body"] for x in f["rows"]], ["Offer this function to the outside under the name \"go\"", "Return x plus y"])

    def test_numbers(self):
        values = {b"\x41\x7f": "i32.const -1", b"\x41\x80\x01": "i32.const 128", b"\x42\x80\x80\x80\x80\x80\x80\x80\x80\x80\x7f": "i64.const -9223372036854775808",
                  b"\x43" + struct.pack("<f", 0.1): "f32.const 0.1", b"\x44" + struct.pack("<d", float("-inf")): "f64.const -inf"}
        for raw, wanted in values.items():
            self.assertEqual(wasm_decode.Module(raw).instruction(wasm_decode.Bytes(raw), {})[1], wanted)
        for bad in (b"\x41\x80\x80\x80\x80\x80\x00", b"\x41\xff\xff\xff\xff\x0f", b"\x10\xff\xff\xff\xff\x7f"):
            with self.assertRaises(wasm_decode.Damaged):
                wasm_decode.Module(bad).instruction(wasm_decode.Bytes(bad), {})

    def test_every_instruction_has_a_rule_or_is_marked(self):
        names = [*wasm_decode.PLAIN.values(), *wasm_decode.MEMORY.values(), *wasm_decode.FC.values(), *wasm_decode.SIMD.values(), *wasm_decode.ATOMIC.values()]
        self.assertEqual(len(wasm_decode.SIMD), 256)  # 236 of the standard, 20 relaxed
        r = read("(func\n" + "\n".join(names) + "\n)\n")
        self.assertEqual(r["build"]["faults"], [])

    def test_unknown_instruction_in_a_compiled_file(self):
        r = read(compiled(b"\x20\x00\xf7", ADD, names=False))
        self.assertIn("unknown instruction 0xf7", r["issues"][0])
        self.assertTrue(any(x["body"].startswith("Not explained") for x in r["functions"][1]["rows"]))
        self.assertIn("Return variable 0 plus variable 1", [x["body"] for f in r["functions"] for x in f["rows"]])

    def test_other_kinds_of_file(self):
        self.assertIn("component", read(b"\0asm\x0d\0\x01\0")["issues"][0])
        self.assertIn("version", read(b"\0asm\x02\0\0\0")["issues"][0])
        self.assertTrue(read(b"\0asm")["issues"])

    def test_cut_and_damaged(self):
        whole = compiled(ADD, b"\x02\x7f\x20\x00\x0d\x00\x0b", b"\x03\x40\x20\x00\x0d\x00\x0b\x41\x00")
        draw = random.Random(5)
        for i in range(300):
            data = bytearray(whole[: draw.randrange(4, len(whole))] if i % 2 else whole)
            if not i % 2:
                for _ in range(draw.randrange(1, 4)):
                    data[draw.randrange(8, len(data))] = draw.randrange(256)
            r = read(bytes(data))
            self.assertEqual(r["build"].get("faults", []), [], bytes(data))
            json.dumps(r)

    def test_damage_after_unreachable_and_in_a_fixed_value(self):
        for data in (compiled(b"\x00\x10\x00\x1a\x1a\x02\x40\x0b"), b"\0asm\x01\0\0\0" + section(6, vector(b"\x7f\x00\xf0\x0b"))):
            r = read(data)
            self.assertFalse([x for f in r["functions"] for x in f["rows"] if not 1 <= x["line"] <= x["end"] <= len(r["code"])])
        self.assertIn("unknown instruction", read(data)["issues"][0])

    def test_a_function_that_is_cut_off_has_no_broken_blocks(self):
        body = b"\x02\x40" * 3 + b"\x20\x00\x1a" * 40_000 + b"\x0b" * 3 + ADD
        r = read(compiled(body, body, body))
        self.assertEqual([i for i in r["issues"] if "could not be read" in i], [])
        self.assertIn("The rest of this function is not shown", [x["body"] for f in r["functions"] for x in f["rows"]])
        self.assertFalse([x for f in r["functions"] for x in f["rows"] if x["tag"] == "Review"])

    def test_a_list_cut_at_the_limit_is_reported_once(self):
        data = b"\0asm\x01\0\0\0" + section(11, vector(*[b"\x01\x01a"] * (wasm_decode.ITEMS + 5)))
        self.assertEqual(len(read(data)["issues"]), 1)

    def test_a_large_file_says_what_is_left_out(self):
        body = ADD + b"\x1a" + (b"\x20\x00\x1a" * 500) + ADD
        r = read(compiled(*[body] * 200))
        self.assertTrue(any("200 functions" in i for i in r["issues"]), r["issues"])


if __name__ == "__main__":
    unittest.main()
