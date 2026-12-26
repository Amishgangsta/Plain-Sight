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
"""YAML: what each setting is set to, and what the key settings of well known files mean."""
import unittest
from language_checks import checks
from test_everyday import read

Common = checks(
    "yaml", "yaml",
    expected={
        "shop": ["shop is a group of 10 settings", "name is set to \"Leaf and Cup\"", "opened is set to 2021-04-17", "open_on_sundays is set to no", "newsletter is set to on (true)", "fax is set to empty (null)"],
        "server": ["port is set to 8080", "largest_upload is set to 0x200000", "wait_at_most is set to .inf"],
        "defaults": ["defaults is a group of 4 settings (marked standard, to be used again)", "languages is a list of 2 entries", "Entry: \"en\""],
        "products": ["Entry 1 is a group of 3 settings", "tags is set to an empty list"],
        "branches": ["Take over the settings marked standard"],
        "featured": ["featured is set to the same as what is marked gift"],
        "messages": ["receipt is set to the text \"Thank you for your order.\\nSee you soon.\", kept line by line", "long_line is set to \"this sentence goes on over two lines\""],
        "special": ["code is set to \"1234\"", "secret_key is set to \"ShopKey\", of the special kind !Ref", "empty_group is set to an empty group"],
    },
    links=("branches", "defaults"),
    good="part%d:\n  size: %d\n", bad="bad: [1, 2\n",
    deep=("a: ", "[", "1", "]", "", "a:\n"),
    shapes=[(2, 20, [0, 0], "[{}, {}]"), (2, 20, [0, 0], "{{u: {}, v: {}}}"), (1, 20, [0], "[{}]"), (1, 20, [0], "{{u: {}}}"), (1, 20, [0], "{{{}: 1}}")],
    around=("", "x: {}", ""), once=r"^(?:%YAML 1\.2|---)$")


class Yaml(unittest.TestCase):
    def said(self, text):
        report = read("yaml", text)
        self.assertEqual(report["build"]["faults"], [])
        return [row["body"] for f in report["functions"] for row in f["rows"]]

    def one(self, text, sentence):
        self.assertEqual(self.said(text), [sentence])

    def test_kinds_of_values(self):
        for text, sentence in (
            ("a: 5", "a is set to 5"), ("a: '5'", "a is set to \"5\""), ("a: !!str 5", "a is set to \"5\""), ("a: !!int '5'", "a is set to 5"),
            ("a: yes", "a is set to yes"), ("a: \"yes\"", "a is set to \"yes\""), ("a: !!str yes", "a is set to \"yes\""), ("a: True", "a is set to on (true)"),
            ("a:", "a is set to empty (null)"), ("a: ~", "a is set to empty (null)"), ("a: \"null\"", "a is set to \"null\""), ("a: -.inf", "a is set to -.inf"),
            ("\"true\": 1", "\"true\" is set to 1"), ("true: 1", "true is set to 1"),
            ("a: 'x\\n'", "a is set to \"x\\n\" (the backslashes are ordinary characters)"), ("a: \"x\\n\"", "a is set to \"x\\n\""),
            ("a: \"say \\\"hi\\\"\"", "a is set to “say \"hi\"”"), ("a: 'it''s'", "a is set to \"it's\""),
        ):
            with self.subTest(text):
                self.one(text + "\n", sentence)

    def test_block_texts(self):
        self.one("a: |\n  x\n  y\n", "a is set to the text \"x\\ny\", kept line by line")
        self.one("a: >\n  x\n  y\n\n  z\n", "a is set to the text \"x y\\nz\", its single line breaks turned into spaces")
        self.one("a: |-\n  x\n", "a is set to the text \"x\", kept line by line, without a line break at the end")
        self.one("a: >+\n  x\n\n", "a is set to the text \"x\", its single line breaks turned into spaces, keeping the empty lines at its end")
        self.one("a: |2\n    x\n  y\n", "a is set to the text \"  x\\ny\", kept line by line")

    def test_written_backslashes_are_told_apart(self):
        self.one("a: |\n  x\\ny\n", "a is set to the text \"x\\ny\", kept line by line (the backslashes are ordinary characters)")
        self.one("'x\\ny': 1\n", "\"x\\ny\" (the backslashes are ordinary characters) is set to 1")
        self.one("a: !!bool yes\n", "a is set to yes")

    def test_marks_and_merges(self):
        said = self.said("base: &b {x: 1}\nmore:\n  <<: *b\n  y: *b\n")
        self.assertIn("base is a group of one setting (marked b, to be used again)", said)
        self.assertIn("Take over the settings marked b", said)
        self.assertIn("y is set to the same as what is marked b", said)

    def test_unknown_mark_is_not_guessed(self):
        self.one("x: *nothing\n", "Not explained: “x: *nothing”")

    def test_unreadable_part_is_not_guessed(self):
        report = read("yaml", "good: 1\nbad: [1, 2\nalso: 3\n")
        said = [row["body"] for f in report["functions"] for row in f["rows"]]
        self.assertEqual(sorted(said), sorted(["good is set to 1", "Not explained: “bad: [1, 2”", "also is set to 3"]))
        self.assertTrue(report["issues"])

    def test_templates(self):
        report = read("yaml", "{{- if .on }}\nname: {{ .Values.name }}\nlabels:\n  {{- include \"x\" . | nindent 4 }}\nspec:\n  {{- with .x }}\n  a: 1\n  {{- else }}\n  a: 2\n  {{- end }}\n{{- end }}\n")
        said = [row["body"] for f in report["functions"] for row in f["rows"]]
        for sentence in ("When the template is filled in, keep the lines before line 11 only if “.on” is on or has a value", "name is set to a value filled in later by a template: “{{ .Values.name }}”",
                         "labels is filled in by the template", "When the template is filled in, put the template named \"x\" here", "spec is a group of settings, partly made by a template",
                         "When the template is filled in, keep the lines before line 8 only if “.x” has a value, which a dot stands for there", "Otherwise, keep the lines before line 10",
                         "End of the part of the template that starts at line 6", "End of the part of the template that starts at line 1"):
            self.assertIn(sentence, said)
        self.assertEqual((report["issues"], report["build"]["explained"]), ([], [11, 11]))

    def test_template_comment_over_several_lines(self):
        for comment in ("{{- /*\nDo not change: read this first\nhttps://example.com\n*/ -}}\n", "{{/*\nDo not change: read this first\n*/}}\n"):
            report = read("yaml", comment + "a: 1\n")
            self.assertEqual([row["body"] for f in report["functions"] for row in f["rows"]], ["a is set to 1"])
            self.assertEqual((report["issues"], report["build"]["explained"]), ([], [1, 1]))

    def test_template_repeats_and_values(self):
        said = self.said("{{- $n := .Values.n }}\ndata:\n  {{- range $k, $v := .Values.d }}\n  x: 1\n  {{- end }}\n  {{ toYaml .Values.e | nindent 2 }}\n")
        for sentence in ("When the template is filled in, remember $n as “.Values.n”", "When the template is filled in, repeat the lines before line 5 for each entry of “.Values.d”, named $k, $v",
                         "When the template is filled in, put “.Values.e” here, written as YAML", "data is a group of settings, partly made by a template"):
            self.assertIn(sentence, said)

    def test_key_the_template_may_fill(self):
        said = self.said("a:\n  list:\n{{ toYaml .x | indent 2 }}\n{{- if .y }}\n{{- end }}\n")
        self.assertIn("list has no value written here; the template may fill it in", said)

    def test_marks_that_do_not_add_up_are_not_guessed(self):
        for text in ("{{- if .x }}\na: 1\n", "a: 1\n{{- end }}\nb: 2\n"):
            report = read("yaml", text)
            said = [row["body"] for f in report["functions"] for row in f["rows"]]
            self.assertTrue(said and all(sentence.startswith("Not explained") for sentence in said), said)
            self.assertEqual(report["build"]["explained"][0], 0)
            self.assertTrue(report["issues"])

    def test_several_documents(self):
        names = [f["name"] for f in read("yaml", "a: 1\n---\nb: 2\n")["functions"]]
        self.assertEqual(names, ["Document 1", "Document 2"])

    def test_workflow(self):
        text = ("name: CI\non:\n  push:\n    branches: [main]\n  schedule:\n    - cron: '0 5 * * 1'\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
                "      - name: Test\n        run: |\n          make\n          make test\n        env:\n          KEY: ${{ secrets.KEY }}\n  ship:\n    needs: build\n    if: github.ref == 'x'\n    runs-on: ubuntu-latest\n    steps: []\n")
        said = self.said(text)
        for sentence in ("Start when changes are pushed to the repository", "Only for the branches \"main\"", "At the times given by the schedule \"0 5 * * 1\"",
                         "Use the ready-made action \"actions/checkout@v4\"", "Run these commands", "Command line: “make test”",
                         "The system setting KEY is set to the secret KEY", "It waits for the job build first", "Only when “github.ref == 'x'”"):
            self.assertIn(sentence, said)
        report = read("yaml", text)
        ship = next(f for f in report["functions"] if f["name"] == "The job ship")
        self.assertEqual([c["wanted"] for c in ship["calls"]], [["The job build"]])

    def test_on_without_jobs_is_ordinary(self):
        self.one("on: push\n", "on is set to \"push\"")

    def test_compose(self):
        said = self.said("services:\n  web:\n    image: nginx\n    restart: unless-stopped\n    ports: ['8080:80', '127.0.0.1:53:53/udp', '${P}:80']\n    volumes: ['data:/var/data:ro', './a:/b']\n"
                         "    environment: ['A=1', 'B']\n    depends_on:\n      db:\n        condition: service_healthy\n  db:\n    image: postgres\n")
        for sentence in ("Start it from the image \"nginx\"", "Start it again when it stops, unless somebody stopped it", "Port 8080 of this computer leads to port 80 inside the container",
                         "Port 53 of this computer’s address 127.0.0.1 leads to port 53 inside the container, for udp traffic", "Entry: \"${P}:80\"",
                         "The storage area data appears inside the container at /var/data, only for reading", "The file or folder ./a of this computer appears inside the container at /b",
                         "The system setting A is set to \"1\"", "The system setting B is passed on from this computer", "It starts after the service db", "Wait until it reports that it is healthy"):
            self.assertIn(sentence, said)

    def test_kubernetes(self):
        said = self.said("apiVersion: apps/v1\nkind: Deployment\nspec:\n  replicas: 1\n  template:\n    spec:\n      containers:\n        - image: a:1\n          ports:\n            - containerPort: 80\n")
        for sentence in ("This describes a Deployment: it keeps copies of a program running", "Keep one copy running", "Start it from the image \"a:1\"", "It listens on port 80"):
            self.assertIn(sentence, said)

    def test_playbook(self):
        said = self.said("- hosts: web\n  become: true\n  tasks:\n    - name: Install\n      apt:\n        name: nginx\n      when: ok\n      notify: restart\n    - command: ls /\n  handlers:\n    - name: restart\n      service: name=nginx\n")
        for sentence in ("Do this on the machines \"web\"", "Do this with administrator rights", "Task 1, called \"Install\"", "Use the module apt with these settings",
                         "Only when “ok”", "If this changed something, later run the handler \"restart\"", "Run the command “ls /”", "Use the module service with \"name=nginx\""):
            self.assertIn(sentence, said)

    def test_openapi(self):
        said = self.said("openapi: 3.0.0\npaths:\n  /tea:\n    get:\n      responses:\n        '200':\n          description: ok\n")
        for sentence in ("This describes a web interface, in OpenAPI version 3.0.0", "The address \"/tea\"", "What a GET request does", "The answer with the code 200"):
            self.assertIn(sentence, said)

    def test_damaged_and_deep(self):
        for text in ("a: [", "a: \"", "{{{", "- - - :\n ? :", "a: &x\nb: *x\n c", "\t\tx", "a: " + "[" * 200 + "]" * 200, "%YAML\n---", "? \n: ", "&a\n*a", "!!str\n", "--- |\n x\n", ": :\n"):
            with self.subTest(text[:20]):
                report = read("yaml", text)
                self.assertEqual(report["build"]["faults"], [])
                done, all_ = report["build"]["explained"]
                self.assertLessEqual(done, all_)

    def test_more_levels_than_the_parser_holds(self):
        for text in ("".join(" " * i + "a:\n" for i in range(400)), "- " * 400 + "x\n"):
            report = read("yaml", text)
            self.assertEqual((report["issues"], report["functions"]), (["This file is nested too deeply to be explained."], []))


if __name__ == "__main__":
    unittest.main()
