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
"""XML: the tests every language passes, and what is special about XML and the kinds written in it."""
import json, unittest

import analyze_code, filetypes
from language_checks import checks

Common = checks("xml", "xml", expected={
        "shop": ["This is an XML file, version 1.0. The text encoding is UTF-8. It needs no other file to be read", "Use the styles in shop.xsl", "This is a document of the kind shop",
                 "The short name owner stands for \"Green Leaf Teas\"", "product may have the setting category, the id of another part, must be filled in", "shop is a group of 5 settings",
                 "Its shape is described in shop.xsd"],
        "settings": ["settings is a group of 6 settings", "name is set to \"Green Leaf Teas\"", "open is set to on (true)", "tax is set to 0.19, its currency is \"EUR\"",
                     "theme is there, with nothing in it", "note is set to empty (null)", "hours is a list of 2 entries"],
        "categories": ["categories is a list of 2 entries", "category is set to \"Tea & herbs\", its id is \"tea\""],
        "products": ["name is set to \"Grüner Tee\", written in the language de", "tags is a list of 2 entries", "description is set to \"Holds <300 ml> & keeps heat.\""],
        "delivery": ["delivery is a list of 2 entries, its free-from is 30", "cost is set to 4.90, its currency is \"EUR\""],
        "about": ["p holds text with one part in it", "The text \"tea since © 2019.\"", "opening is set to \"Mon  -  Fri\", with its spaces and line breaks kept",
                  "An instruction for the program that reads this, called printer: \"two-sided\""],
    }, links=("products", "categories"), good="<item a=\"%d\"><size>%d</size></item>\n", bad="<<< </x>\n",
    deep=("<r>", "<a>", "1", "</a>", "</r>", "<a>\n"),
    shapes=[(1, 20, [0], "<e>{}</e>"), (1, 20, [0], "<f>{}</f>"), (2, 20, [0, 0], "<e><k>{}</k><m>{}</m></e>"), (1, 20, [0], "<e v=\"1\">{}</e>"),
            (1, 20, [0], "<e w=\"1\">{}</e>"), (1, 20, [0], "<e v=\"true\">{}</e>"), (1, 20, [0], "<e><![CDATA[y]]>{}</e>"), (2, 20, [0, 0], "<e>{} {}</e>"),
            (1, 20, [0], "<e><k/>{}</e>"), (1, 20, [0], "<e xml:lang=\"fr\">{}</e>"), (1, 20, [0], "<e>&amp;{}</e>"), (1, 20, [0], "<e>12<k>{}</k></e>")],
    around=("<r>", "{}", "</r>"), once=r"^<\?xml .*\?>$")


def read(text, name="file"):
    return analyze_code.analyze(text if isinstance(text, bytes) else text.encode(), filetypes.LANGUAGES["xml"], name)


def rows(report):
    return [r["body"] for f in report["functions"] for r in f["rows"]]


class Xml(unittest.TestCase):
    def says(self, text, *wanted):
        report = read(text)
        self.assertEqual((report["issues"], report["build"]["faults"]), ([], []), text)
        self.assertEqual(*report["build"]["explained"])
        for sentence in wanted:
            self.assertIn(sentence, rows(report), text)
        return report

    def test_values(self):
        self.says("<a><b>007</b><c>TRUE</c><d>false</d><e></e><f>null</f></a>", "b is set to 007", "c is set to \"TRUE\"", "d is set to off (false)", "e is there, with nothing in it", "f is set to \"null\"")

    def test_blank_and_spaced_values_are_told_apart(self):
        self.says("<r><a>&#10;</a></r>", 'a is set to "\\n"')
        self.says("<r><a>x\\ny</a></r>", 'a is set to "x\\ny" (the backslashes are ordinary characters)')
        self.says('<r><a v=" x"/></r>', 'a, its v is " x"')

    def test_attribute_and_child_differ(self):
        self.says("<r><a v=\"1\"/>\n<a>1</a>\n<a><v>1</v></a></r>", "a, its v is 1", "a is set to 1", "a is a group of one setting")

    def test_many_settings_get_rows_of_their_own(self):
        self.says("<r>\n<a x=\"1\"\n   y=\"2\"/>\n</r>", "Its x is 1", "Its y is 2")

    def test_schema(self):
        self.says('<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">\n<xs:complexType name="Item"><xs:sequence>\n<xs:element name="price" type="xs:decimal" minOccurs="0"/>\n</xs:sequence></xs:complexType>\n<xs:element name="item" type="Item" maxOccurs="unbounded"/>\n</xs:schema>',
                  "This file describes the shape other files must have", "The kind of element called Item", "These, in this order", "An element price, holding a number, may be left out", "An element item, holding a value of the type Item, at least once")
        report = read('<schema xmlns="http://www.w3.org/2001/XMLSchema"><complexType name="Item"><sequence><element name="price" type="decimal"/></sequence></complexType></schema>')
        self.assertEqual([(c["name"], [f["name"] for f in c["fields"]]) for c in report["classes"]], [("Item", ["price"])])

    def test_transformation(self):
        report = self.says('<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n<xsl:template match="/">\n<ul><xsl:for-each select="item">\n<xsl:if test="@n != 0"><xsl:call-template name="row"/></xsl:if>\n</xsl:for-each></ul>\n</xsl:template>\n<xsl:template name="row"><li><xsl:value-of select="."/></li></xsl:template>\n</xsl:stylesheet>',
                           "How to show the whole document", "Write the element ul into the result", "Repeat for each of the part item", "Only when the setting n is not equal to 0", "Run the template called row", "Write the current part into the result")
        start = next(f for f in report["functions"] if f.get("start"))
        self.assertEqual([c["wanted"] for c in start["calls"]], [["template row"]])

    def test_match_and_select(self):
        xsl = '<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n<xsl:template match="%s"><xsl:apply-templates select="%s"/></xsl:template>\n</xsl:stylesheet>'
        for path, match, select in (
                ("*", "any element", "every element directly inside the current part"),
                ("@*", "any setting", "every setting of the current part"),
                ("node()", "any element, text, comment or instruction", "everything directly inside the current part"),
                ("text()", "any text", "the text directly inside the current part"),
                ("/", "the whole document", "the whole document"),
                ("a", "an element called a", "the part a"),
                ("a|b", "an element called a or an element called b", "the part a and the part b"),
                ("a/b", "an element called b directly inside an element called a", "the part b directly inside the part a"),
                ("*|@*", "any element or any setting", "every element directly inside the current part and every setting of the current part"),
                ("a[@x='1']", "an element called a, only if the setting x equals \"1\"", "“a[@x='1']”")):
            self.says(xsl % (path, path), "How to show " + match, "Apply the matching templates to " + select)

    def test_patterns_with_conditions(self):
        xsl = '<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n<xsl:template match="%s"/>\n</xsl:stylesheet>'
        for path, match in (
                ("//a", "an element called a"),
                ("/a", "an element called a at the top of the document"),
                ("a//b", "an element called b inside an element called a"),
                ("a[2]", "an element called a, only if it is number 2 of those beside it"),
                ("a[@x]|b", "(an element called a, only if the setting x is there) or an element called b"),
                ("*[contains(@class,' a|b ')]", "any element, only if this is true: “contains(@class,' a|b ')”"),
                ("a[@x]/b", "an element called b directly inside (an element called a, only if the setting x is there)"),
                ("id('x')", "“id('x')”")):
            self.says(xsl % path, "How to show " + match)

    def test_where_the_text_goes(self):
        self.says('<xsl:stylesheet xmlns:xsl="http://www.w3.org/1999/XSL/Transform">\n<xsl:template match="a/@b|c">\n<xsl:message><xsl:text>bad</xsl:text><xsl:value-of select="."/></xsl:message>\n<xsl:text>&#10;x</xsl:text><xsl:value-of select="d/@e"/>\n</xsl:template>\n</xsl:stylesheet>',
                  "How to show (any setting called b of an element called a) or an element called c", "Add the text \"bad\" to it", "Add the current part to it",
                  "Write the text \"\\nx\" into the result", "Write the setting e of the part d into the result")

    def test_drawing(self):
        self.says('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 20">\n<rect width="4" height="5" x="1" y="2" fill="none"/>\n<circle r="3"/></svg>',
                  "A drawing, it shows the area from 0, 0 that is 10 wide and 20 tall", "A rectangle 4 wide and 5 tall, its corner at 1, 2, not filled", "A circle with radius 3")

    def test_property_list(self):
        self.says('<plist version="1.0"><dict>\n<key>Name</key><string>true</string>\n<key>On</key><true/>\n<key>L</key><array><integer>1</integer><integer>2</integer></array>\n</dict></plist>',
                  "A list of settings for a program (property list)", "Name is set to \"true\"", "On is set to on (true)", "L is a list of 2 entries", "entry 2 is set to 2")

    def test_maven(self):
        self.says('<project xmlns="http://maven.apache.org/POM/4.0.0">\n<dependencies>\n<dependency><groupId>org.x</groupId><artifactId>y</artifactId><version>2</version><scope>test</scope></dependency>\n</dependencies></project>',
                  "The description of a project that Maven builds", "Needs the package org.x:y, version 2, only for tests")

    def test_android(self):
        self.says('<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android">\n<TextView android:id="@+id/title" android:text="@string/hello"/>\n</LinearLayout>',
                  "A piece of text, called title, showing the stored string called hello")

    def test_entities(self):
        self.says('<!DOCTYPE a [<!ENTITY x "<b/>">]>\n<a>&x; &lt; &#65;</a>', "a is set to \"&x; < A\"")

    def test_encodings(self):
        text = '<?xml version="1.0" encoding="ISO-8859-1"?>\n<a>é</a>'
        self.assertIn("a is set to \"é\"", rows(read(text.encode("latin-1"))))
        self.assertEqual(read(b'<?xml version="1.0" encoding="UTF-8"?><a>\xe9</a>')["issues"], ["This file says it is written in another text encoding than it is, so it cannot be read."])
        self.assertEqual(read(b"bplist00\xd1\x01\x02")["issues"], ["This is not a text file, so it cannot be read as source code."])

    def test_never_closed_is_not_explained(self):
        report = read("<r>\n<a>\n<b>1</b>\n</r>")
        self.assertIn("Not explained: “<a>”", rows(report))
        self.assertIn("b is set to 1", rows(report))
        self.assertTrue(report["issues"])
        self.assertNotIn("a is a group of one setting", rows(report))

    def test_what_cannot_be_read_is_not_guessed(self):
        for text, line in (("<r>\n<a x=1>2</a>\n</r>", 2), ("<r>\n<a>fish & chips</a>\n</r>", 2), ("<r>\n<a>&nothere;</a>\n</r>", 2), ("<r>\n<a x=\"1\" x=\"2\"/>\n</r>", 2), ("<r>\n</z>\n</r>", 2)):
            report = read(text)
            review = [r for f in report["functions"] for r in f["rows"] if r["tag"] == "Review"]
            self.assertTrue(review and report["issues"], text)
            self.assertTrue(all(r["line"] == line for r in review), text)
            self.assertNotIn("x is", json.dumps(rows(report)), text)


if __name__ == "__main__":
    unittest.main()
