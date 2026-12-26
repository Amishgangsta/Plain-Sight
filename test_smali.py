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
"""Smali: the tests every language passes, what is special about it, and every instruction of the published set."""
import collections, unittest

import analyze_code, filetypes
from language_checks import checks

Common = checks(
    "smali", "smali",
    expected={
        "Definitions": ["Define the class Till. Marked as: open to all code", "It is based on Object", "Made from the source file Till.java",
                        "All objects of the class share TAG (String), starting as \"Till\". Marked as: only for this class and cannot be changed",
                        "Each object has total (whole number). Marked as: only for this class"],
        "Till.Till": ["Start with the setup of the class this one is based on", "Set this object’s total to v0"],
        "Till.main": ["Set v0 to a new Till", "Set v2 to the result of calling addAll on v0 with v1", "Set v2 to the result of calling sizeName on Till with v2",
                      "Print v2", "The values stored at :array_0, 4 bytes each: 2, 5 and 9"],
        "Till.sizeName": ["Choose where to continue using amount, by the table at :pswitch_data_0. If no value matches, go on below", "If amount is 1, continue at :pswitch_1"],
        "Till.addAll": ["Set v1 to the number of items in prices", "If v0 is at least v1, continue at :cond_0", "If v2 is at most 0, continue at :cond_1", "Add v2 to v3", "Go back to :goto_0"],
        "Till.read": [":try_start_0: from here to :try_end_0, errors are caught", "If a step from :try_start_0 to :try_end_0 raises NumberFormatException, continue at :catch_0",
                      "Set v0 to the error that was caught", "Write an error to the app’s log under v1: v0"],
    },
    links=("Till.main", "Till.addAll"),
    good=".method public f%d()I\n    .registers 2\n    const/16 v0, %d\n    return v0\n.end method\n",
    bad=".method ( {{ \"\n",
    deep=(".class La;\n.annotation system Lb;\n    v = ", "{", "1", "}", "\n.end annotation\n", ".annotation runtime La;\n"),
)


def read(text):
    return analyze_code.analyze(text.encode(), filetypes.LANGUAGES["smali"], "t")


def rows(body, head=".method public static f(IZLjava/lang/String;J)V", registers=".registers 10"):
    """The sentences for these lines inside a function; its parameters are p0 (number), p1 (yes or no), p2 (text), p3 (large)."""
    r = read(f".class public LT;\n{head}\n    {registers}\n{body}\n.end method\n")
    assert not r["build"]["faults"], r["build"]["faults"]
    f = next(f for f in r["functions"] if f["name"].startswith("T."))
    said = [x["body"] for x in f["rows"]]
    places = [x for x in said if x.startswith("Places set aside for values")]
    assert len(places) == 1, said
    said.remove(places[0])
    return said[1:]


def one(body, **how):
    found = rows(body, **how)
    assert len(found) == 1, found
    return found[0]


class Smali(unittest.TestCase):
    def test_parameters_and_wide_values(self):
        self.assertEqual(rows('.param p3, "when"    # J\n    return-wide p3'), ["Return when"])
        r = read(".class LT;\n.method public g(JI)V\n    .registers 6\n    .param p1, \"a\"\n    .param p3, \"b\"\n    add-int v0, p3, p0\n.end method\n")
        self.assertEqual(r["functions"][-1]["signature"], "g(large whole number a, whole number b)")
        self.assertEqual(r["functions"][-1]["rows"][-1]["body"], "Set v0 to b plus this object")

    def test_old_parameter_names(self):
        self.assertEqual(rows('.parameter "count"\n    .parameter\n    .prologue\n    return p0'), ["Return count"])

    def test_a_parameter_that_is_overwritten_keeps_its_register_name(self):
        found = rows('.param p0, "count"\n    const/4 p0, 0x1\n    return p0')
        self.assertEqual(found, ["Set p0 to 1", "Return p0"])

    def test_this_object_overwritten(self):
        found = rows("move-object p0, p1\n    return-object p0", head=".method public f(Ljava/lang/Object;)Ljava/lang/Object;", registers=".registers 2")
        self.assertEqual(found, ["Set p0 to p1", "Return p0"])

    def test_test_against_zero_says_only_what_is_certain(self):
        self.assertEqual(one("if-eqz p0, :a"), "If p0 equals 0, continue at :a")
        self.assertEqual(one("if-eqz p1, :a"), "If p1 is not true, continue at :a")
        self.assertEqual(one("if-nez p2, :a"), "If p2 is set, continue at :a")
        self.assertEqual(one("if-eqz v0, :a"), "If v0 is 0, false or nothing, continue at :a")
        # After a place that can be jumped to, nothing is known about a register any more.
        self.assertEqual(rows("const-string v0, \"x\"\n    :b\n    if-eqz v0, :a")[-1], "If v0 is 0, false or nothing, continue at :a")

    def test_comparing_and_jumping_is_one_test(self):
        self.assertEqual(one("cmpg-float v0, v1, v2\n    if-gez v0, :a"), "If v1 is at least v2, or either is not a number, continue at :a")
        self.assertEqual(one("cmpl-float v0, v1, v2\n    if-gez v0, :a"), "If v1 is at least v2, continue at :a")
        self.assertEqual(one("cmp-long v0, v1, v3\n    if-eqz v0, :a"), "If v1 equals v3, continue at :a")

    def test_order_of_values(self):
        self.assertEqual(one("rsub-int v0, v1, 0xa"), "Set v0 to 10 minus v1")
        self.assertEqual(one("rsub-int/lit8 v0, v1, 0xa"), "Set v0 to 10 minus v1")
        self.assertEqual(one("sub-int v0, v1, v0"), "Set v0 to v1 minus v0")
        self.assertEqual(one("sub-int/2addr v0, v1"), "Subtract v1 from v0")
        self.assertEqual(one("div-int v0, v1, v2"), "Set v0 to v1 divided by v2, dropping the remainder")
        self.assertEqual(one("div-float v0, v1, v2"), "Set v0 to v1 divided by v2")

    def test_a_call_and_its_result_are_one_step(self):
        self.assertEqual(one("invoke-virtual {p2}, Ljava/lang/String;->length()I\n\n    move-result v0"), "Set v0 to the result of calling length on p2")
        # With a place to jump to in between they stay apart.
        self.assertEqual(rows("invoke-static {}, LA;->g()I\n    :here\n    move-result v0"),
                         ["Call g on A", "The part below is called :here", "Set v0 to the result of the call just made"])

    def test_a_large_value_is_one_argument(self):
        self.assertEqual(one("invoke-static {p3, p4, p0}, LA;->g(JI)V"), "Call g on A with p3 and p0")

    def test_making_an_object(self):
        self.assertEqual(one("new-instance v0, LA;\n    invoke-direct {v0, p0}, LA;-><init>(I)V"), "Set v0 to a new A using p0")
        self.assertEqual(rows("new-instance v0, LA;\n    const/4 v1, 0x1\n    invoke-direct {v0, v1}, LA;-><init>(I)V"),
                         ["Set v0 to a new A, not set up yet", "Set v1 to 1", "Set up the new A in v0 using v1"])

    def test_two_classes_with_the_same_last_name(self):
        self.assertEqual(rows("invoke-static {}, La/Date;->g()V\n    check-cast v0, Lb/Date;"),
                         ["Call g on a.Date", "Make sure v0 fits the type b.Date, raising an error if it does not"])

    def test_text_with_a_comment_sign(self):
        self.assertEqual(one('const-string v0, "a # b \\" c"    # note'), "Set v0 to “a # b \\\" c”")

    def test_notes_for_debuggers_belong_to_the_step_beside_them(self):
        r = read('.class LT;\n.method static f()V\n    .registers 1\n    .line 3\n    const/4 v0, 0x1\n    .local v0, "x":I\n    return-void\n.end method\n')
        self.assertEqual([(x["line"], x["end"]) for x in r["functions"][-1]["rows"][1:]], [(3, 3), (4, 6), (7, 7)])
        self.assertEqual(*r["build"]["explained"])

    def test_annotation_with_a_list_of_subannotations(self):
        r = read(".class LA;\n.method f()V\n    .registers 1\n    .annotation runtime Lv/Property;\n        mapping = {\n            .subannotation Lv/Map;\n"
                 "                from = 0x0\n                to = \"VISIBLE\"\n            .end subannotation,\n            .subannotation Lv/Map;\n                from = 0x4\n"
                 "                to = \"GONE\"\n            .end subannotation\n        }\n    .end annotation\n    return-void\n.end method\n")
        self.assertEqual(*r["build"]["explained"])
        self.assertEqual(r["functions"][-1]["rows"][1]["body"],
                         "Mark the definition with Property: mapping set to the list (Map with from set to 0 and to set to \"VISIBLE\") and (Map with from set to 4 and to set to \"GONE\")")

    def test_a_switch_is_a_branch(self):
        r = read(".class LA;\n.method f(I)V\n    .registers 2\n    packed-switch p1, :t\n    return-void\n    :t\n    .packed-switch 0x1\n        :a\n    .end packed-switch\n.end method\n")
        tags = {x["tag"] for f in r["functions"] for x in f["rows"]}
        self.assertIn("Branch", tags)
        self.assertLessEqual(tags, {"Action", "Prepare", "Check", "Else", "Loop", "Branch", "Case", "Guard", "Try", "Catch", "Exit", "Return", "Function"})

    def test_a_table_used_with_two_registers_names_neither(self):
        found = rows("packed-switch v0, :t\n    packed-switch v1, :t\n    :t\n    .packed-switch 0x1\n        :a\n    .end packed-switch")
        self.assertEqual(found[-1], "For the value 1, continue at :a")

    def test_the_upper_part_of_a_number_as_older_tools_wrote_it(self):
        self.assertEqual(one("const/high16 v0, 0x3fc0"), "Set v0 to 0x3fc00000")
        self.assertEqual(one("const/high16 v0, 0x3fc00000"), "Set v0 to 0x3fc00000")
        self.assertEqual(one("const-wide/high16 v0, 0x3ff0"), "Set v0 to the large number 0x3ff0000000000000")

    def test_a_parameter_keeps_its_kind_after_a_jump_place(self):
        self.assertEqual(rows(":b\n    if-eqz p2, :a")[-1], "If p2 is not set, continue at :a")
        self.assertEqual(rows("const/4 p2, 0x0\n    :b\n    if-eqz p2, :a")[-1], "If p2 is 0, false or nothing, continue at :a")

    def test_calls_the_phone_would_refuse_are_not_explained(self):
        for line in ("invoke-static {v0}, Ljava/lang/Long;->valueOf(J)Ljava/lang/Long;", "invoke-static {}, LA;-><clinit>()V"):
            with self.subTest(line):
                self.assertTrue(one(line).startswith("Not explained: “"))

    def test_the_class_holds_its_functions_and_fields(self):
        r = read(".class LA;\n.field b:I\n.method f()V\n    .registers 1\n    return-void\n.end method\n")
        self.assertEqual([f["owner"] for f in r["functions"] if f["name"] == "A.f"], [r["classes"][0]["usr"]])
        self.assertEqual([f["name"] for f in r["classes"][0]["fields"]], ["b"])

    def test_this_object_copied_elsewhere_is_not_a_new_one(self):
        found = rows("move-object v0, p0\n    invoke-direct {v0}, Ljava/lang/Object;-><init>()V", head=".method constructor <init>()V", registers=".registers 2")
        self.assertEqual(found[-1], "Start with the setup of the class this one is based on")

    def test_compiler_made(self):
        r = read(".class LA$1;\n.method static synthetic access$000(LA;)I\n    .registers 1\n    const/4 p0, 0x0\n    return p0\n.end method\n")
        found = [x["body"] for f in r["functions"] for x in f["rows"]]
        self.assertIn("The compiler made this class for a piece of code written inside A", found)
        self.assertIn("The compiler made this function so that an inner class can reach a private part", found)

    def test_what_a_phone_makes_for_itself_is_not_explained(self):
        for line in ("iget-quick v0, v1, field@0x8", "execute-inline {v0}, inline@0x1", "invoke-virtual-quick {v0}, vtable@0x2", "return-void-barrier"):
            with self.subTest(line):
                self.assertEqual(one(line), f"Not explained: “{line}”")

    def test_nothing_is_guessed_from_what_is_written_wrongly(self):
        for line in ("add-int v0, v1", "move v0, 5", "invoke-static {v0}, LA;->g(II)V", "rsub-float v0, v1, v2", "shl-float v0, v1, v2",
                     "shl-int/lit16 v0, v1, 0x1", "add-long/lit8 v0, v1, 0x1", "goto nowhere", "frobnicate v0"):
            with self.subTest(line):
                self.assertTrue(one(line).startswith("Not explained: “"))
        r = read(".class LT;\n.method f()V\n    .registers 1\n    frobnicate v0\n.end method\n")
        self.assertLess(*r["build"]["explained"])


# ---- Every instruction of the published set, each written with the same registers ----
def instructions():
    found = {}

    def add(names, operands):
        for name in names.split():
            found[name] = operands

    add("nop return-void", "")
    add("move move/from16 move/16 move-wide move-wide/from16 move-wide/16 move-object move-object/from16 move-object/16", "v0, v1")
    add("move-result move-result-wide move-result-object move-exception return return-wide return-object monitor-enter monitor-exit throw", "v0")
    add("const/4 const/16 const const/high16 const-wide/16 const-wide/32 const-wide const-wide/high16", "v0, 0x1")
    add("const-string const-string/jumbo", 'v0, "v1"')
    add("const-class check-cast new-instance", "v0, LA;")
    add("instance-of", "v0, v1, LA;")
    add("new-array", "v0, v1, [I")
    add("array-length neg-int not-int neg-long not-long neg-float neg-double", "v0, v1")
    add("filled-new-array", "{v0, v1}, [I")
    add("filled-new-array/range", "{v0 .. v1}, [I")
    add("fill-array-data packed-switch sparse-switch", "v0, :t")
    add("goto goto/16 goto/32", ":t")
    for name in "eq ne lt ge gt le".split():
        add(f"if-{name}", "v0, v1, :t")
        add(f"if-{name}z", "v0, :t")
    add("cmpl-float cmpg-float cmpl-double cmpg-double cmp-long", "v0, v1, v2")
    for width in ("", "-wide", "-object", "-boolean", "-byte", "-char", "-short"):
        add(f"aget{width} aput{width}", "v0, v1, v2")
        add(f"iget{width} iput{width}", "v0, v1, LA;->x:I")
        add(f"sget{width} sput{width}", "v0, LA;->x:I")
    for how in "virtual super direct static interface".split():
        add(f"invoke-{how}", "{v0, v1}, LA;->g(" + ("II" if how == "static" else "I") + ")V")
        add(f"invoke-{how}/range", "{v0 .. v1}, LA;->g(" + ("II" if how == "static" else "I") + ")V")
    for pair in "int-long int-float int-double long-int long-float long-double float-int float-long float-double double-int double-long double-float int-byte int-char int-short".split():
        first, second = pair.split("-")
        add(f"{first}-to-{second}", "v0, v1")
    whole = "add sub mul div rem and or xor shl shr ushr".split()
    for of, names in (("int", whole), ("long", whole), ("float", whole[:5]), ("double", whole[:5])):
        for name in names:
            add(f"{name}-{of}", "v0, v1, v2")
            add(f"{name}-{of}/2addr", "v0, v1")
    for name in "add mul div rem and or xor".split():
        add(f"{name}-int/lit16", "v0, v1, 0x1")
    add("rsub-int", "v0, v1, 0x1")
    for name in "add rsub mul div rem and or xor shl shr ushr".split():
        add(f"{name}-int/lit8", "v0, v1, 0x1")
    add("invoke-polymorphic", "{v0, v1}, Ljava/lang/invoke/MethodHandle;->invoke([Ljava/lang/Object;)Ljava/lang/Object;, (I)V")
    add("invoke-polymorphic/range", "{v0 .. v1}, Ljava/lang/invoke/MethodHandle;->invoke([Ljava/lang/Object;)Ljava/lang/Object;, (I)V")
    add("invoke-custom", '{v0}, call_site_0("g", (I)V)@LA;->b()V')
    add("invoke-custom/range", '{v0 .. v0}, call_site_0("g", (I)V)@LA;->b()V')
    add("const-method-handle", "v0, invoke-static@LA;->g()V")
    add("const-method-type", "v0, (I)V")
    return found


def same_on_purpose(name):
    """Instructions that do the same for a reader: only the size of the number inside the file differs, or the kind of value moved."""
    name = name.removesuffix("/range").removesuffix("/jumbo")
    for group, start in (("move", ("move/", "move-object")), ("large move", ("move-wide",)), ("goto", ("goto",))):
        if name.startswith(start) or name == group:
            return group
    if name.startswith("move-result"):
        return "move-result"
    if name in ("return-wide", "return-object"):
        return "return"
    if name.startswith("const-wide"):
        return "const-wide"
    if name in ("const/4", "const/16", "const/high16"):
        return "const"
    for kind in ("aget", "aput", "iget", "iput", "sget", "sput"):
        if name.startswith(kind):
            return kind
    if name in ("invoke-interface", "invoke-direct"):
        return "invoke-virtual"
    # The kind of number is the registers' business: adding two large numbers is still adding.
    if name.startswith(("neg-", "not-")):
        return name[:3]
    # Both kinds of table give the same choice; the sizes of the numbers compared do not change the question.
    if name.endswith("-switch"):
        return "switch"
    if name.startswith("cmp") and name != "cmp-long":
        return name.rsplit("-", 1)[0]
    if name in ("long-to-int", "float-to-int", "double-to-int"):
        return "to int"
    if name.endswith("-to-long") or name.endswith("-to-float") or name.endswith("-to-double"):
        return "to " + name.rsplit("-", 1)[1]
    op, _, form = name.partition("-")
    of, _, how = form.partition("/")
    if op in "add sub mul div rem and or xor shl shr ushr rsub".split():
        if op == "rsub":
            return "rsub with a number"
        lit = " with a number" if how.startswith("lit") else ""
        if op == "div":
            return ("whole " if of in ("int", "long") else "") + "div" + lit
        return op + lit
    return name


class EveryInstruction(unittest.TestCase):
    def test_all_are_explained_and_read_differently(self):
        said = collections.defaultdict(set)
        all_ = instructions()
        self.assertGreater(len(all_), 220)
        for name, operands in all_.items():
            found = rows(f"    {name} {operands}\n    :t", head=".method static f()V", registers=".registers 6")[0]
            self.assertFalse(found.startswith("Not explained"), name)
            said[found].add(same_on_purpose(name))
        self.assertEqual({k: v for k, v in said.items() if len(v) > 1}, {})


if __name__ == "__main__":
    unittest.main()
