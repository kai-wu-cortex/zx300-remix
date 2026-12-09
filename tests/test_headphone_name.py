"""Exercise persisted identity/name matching without touching device paths."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
CC=shlex.split(os.environ.get('CC','cc'))
@unittest.skipUnless(shutil.which(CC[0]),'C compiler required')
class HeadphoneName(unittest.TestCase):
 def test_persistence_and_mismatched_selection(self):
  with tempfile.TemporaryDirectory() as td:
   exe=Path(td)/('name-test.exe' if os.name=='nt' else 'name-test')
   subprocess.run(CC+['-std=c11','-Wall','-Wextra','-Werror',str(ROOT/'tools/native-cloud/test_headphone_name.c'),'-o',str(exe)],check=True)
   subprocess.run([str(exe)],cwd=td,check=True)
if __name__=='__main__':unittest.main()
