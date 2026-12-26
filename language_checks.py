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
"""The tests every language must pass, for the test file of one language. In test_<language>.py:

    Common = checks("rust", "rs", expected={…}, links=("main", "add"), good="…", bad="…", deep=(…), shapes=[…], around=(…))

They are those of test_everyday.py and test_sentences.py; what the values mean is written there."""
from unittest import mock

import test_everyday, test_sentences


def checks(language, ending, expected, links, good, bad, deep, once=None, sample=None, shapes=None, around=None):
    """`sample`: the name of the file in fixtures/ when it is not everyday.<ending>. `shapes` is left out only for a language without
    values made of other values, such as Assembly."""
    def only(value):
        return {language: value} if value else {}

    everyday = dict(ENDINGS={language: ending}, EXPECTED={language: expected}, LINKS={language: links}, GOOD={language: good}, BAD={language: bad},
                    DEEP={language: deep}, ONCE=only(once), SAMPLES=only(sample))

    class Checks(test_everyday.Everyday):
        test_every_language_is_tested = None  # test_everyday.py does that for all of them

        def setUp(self):
            for module, tables in (test_everyday, everyday), (test_sentences, dict(SHAPES=only(shapes), AROUND=only(around))):
                for name, value in tables.items():
                    self.enterContext(mock.patch.object(module, name, value))

        def test_large_and_deep(self):
            test_everyday.LargeAndDeep.run_all(self, language)

        if shapes:
            def test_different_code_reads_differently(self):
                test_sentences.Sentences.test_different_code_reads_differently(self)

    return Checks
