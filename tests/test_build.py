import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from scripts import build_windows


class AtomicReleaseBuild(unittest.TestCase):
    def test_interrupted_assembly_preserves_previous_verified_archive(self):
        with tempfile.TemporaryDirectory() as work:
            path=Path(work)/'release.zip'
            build_windows.zwrite([('README.txt',b'Previously verified bytes.')],path)
            before=path.read_bytes()
            def incomplete(items, candidate):
                Path(candidate).write_bytes(b'Candidate did not finish.')
                raise OSError('synthetic disk interrupted')
            with patch.object(build_windows,'_write_zip',side_effect=incomplete):
                with self.assertRaises(OSError):
                    build_windows.zwrite([('README.txt',b'New bytes.')],path)
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual([x.name for x in path.parent.iterdir()],['release.zip'])
            with zipfile.ZipFile(path) as old:
                self.assertIsNone(old.testzip())


if __name__=='__main__':
    unittest.main()
