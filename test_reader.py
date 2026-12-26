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
import unittest,tempfile
from app import Project,Path,base
class Reader(unittest.TestCase):
 def test_sample(self):
  p=Project(base/'demo')
  r=p.analyze(0)
  self.assertFalse(r['issues'])
  save,main=r['functions']
  self.assertTrue(any(c['usr']==save['usr'] for c in main['calls']))
  self.assertIn('could not be opened',save['rows'][3]['body'])
  self.assertEqual([s['line'] for s in save['rows'] if s['tag']=='Return'],[17,22,27])
  self.assertIn('existing file',save['summary'])
 def test_events(self):
  path=base/'fixtures/events.cpp'
  r=Project(path).analyze(0)
  self.assertFalse(r['issues'])
  self.assertEqual(r['functions'][-1]['events'],[dict(sender='save',signal='clicked',handler='onSave',line=20)])
 def test_missing_and_changed_header(self):
  with tempfile.TemporaryDirectory() as t:
   d=Path(t)
   header='\n'.join((base/'demo/recording.cpp').read_text().splitlines()[:12])+'\n'
   f=d/'entry.cpp'
   h=d/'status.hpp'
   f.write_text(header+'#include "status.hpp"\nint main(){if(ready()) return 0; else return 1;}')
   p=Project(f)
   self.assertTrue(p.analyze(0)['issues'])
   h.write_text(header+'bool ready();')
   r=p.analyze(0,True)
   self.assertFalse(r['issues'])
   self.assertIn('Else',[s['tag'] for s in r['functions'][0]['rows']])
   self.assertFalse(p.changed(0))
   h.write_text(header+'void ready();')
   self.assertTrue(p.changed(0))
   self.assertTrue(p.analyze(0)['issues'])
 def test_blocked(self):
  with self.assertRaises(ValueError):Project(base/'requirements.txt')
  with self.assertRaises(ValueError):Project(base/'demo').file(-1)
if __name__=='__main__':unittest.main(verbosity=2)
