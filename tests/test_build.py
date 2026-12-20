import tempfile
import unittest
import zipfile
from pathlib import Path, PureWindowsPath, PurePosixPath
from unittest.mock import patch
from scripts import build_windows


class AtomicReleaseBuild(unittest.TestCase):
    def test_installer_compiler_receives_native_paths(self):
        for root, prefix in [(PureWindowsPath('D:/Студия QA'), '/D'), (PurePosixPath('/tmp/Студия QA'), '-D')]:
            stage = root / 'stage'
            args = build_windows.installer_defines(stage,root / 'setup.exe',prefix)
            values = dict(arg.removeprefix(prefix).split('=',1) for arg in args)
            self.assertEqual(values['STUDIO_FILES'],str(stage / '*'))
            self.assertEqual(values['STUDIO_ICON'],str(stage / 'AI Literary Studio.ico'))
            self.assertEqual(values['STUDIO_LICENSE'],str(stage / 'LICENSE'))
            self.assertEqual(values['UNINSTALL_MANIFEST'],str(root / 'uninstall-files.nsh'))
            self.assertEqual(values['LEGACY_MANIFEST'],str(root / 'legacy-files.nsh'))
            self.assertEqual(values['OUTPUT'],str(root / 'setup.exe'))
            self.assertTrue(all(arg.startswith(prefix) for arg in args))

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
