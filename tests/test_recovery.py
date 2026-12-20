import io
import threading
from concurrent.futures import ThreadPoolExecutor
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from core import api, storage as st
from exports import export_book
from exports import recovery as backup


class ProjectBackups(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory(prefix='studio-резерв-')
        self.addCleanup(workspace.cleanup)
        env = patch.dict(os.environ, {'AI_LITERARY_STUDIO_HOME': workspace.name})
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(workspace.name)
        p = api.handle('create_project', {'title': 'Том «Февраль»', 'idea': 'Учебный пример', 'language': 'ru'})['project']
        self.id = p['id']
        self.scene = p['scenes'][0]['id']
        p = api.handle('save_scene', {'project_id': self.id, 'scene_id': self.scene, 'title': 'Зимняя канва', 'text': 'У берега гудёл лёд.\n\n«Ёлки», — прошептал Илья.'})['project']
        api.handle('save_project', {'project': {'id': self.id, 'revision': p['revision'], 'bible': 'Лёд ломается в полдень.', 'notes': 'Заметка о синей куртке', 'canon': [{'title': 'Часы', 'body': 'Наручные.', 'status': 'approved'}]}})
        self.snap = api.handle('snapshot_project', {'project_id': self.id, 'label': 'Вход в архив'})['snapshot']['id']
        st.atomic(st.project_dir(self.id) / 'skills' / 'atmosphere.md', '# Эффект тишины\n\nСлушай место.\n')
        st.atomic(st.project_dir(self.id) / 'recovery' / 'saved-draft.json', st.dump({'id': 'saved-draft', 'scene_id': self.scene, 'text': 'Копия черновика.', 'title': 'Тихий снег', 'status': 'draft', 'seq': 2, 'expected_revision': p['scenes'][0]['revision'], 'base_hash': p['scenes'][0]['hash'], 'updated_at': st.now()}))
        st.atomic(st.project_dir(self.id) / 'index.sqlite3', b'CACHE_PLACEHOLDER')
        st.atomic(self.root / 'credential-fixture.txt', 'SYNTHETIC_CREDENTIAL_SENTINEL')
        st.atomic(self.root / 'skills' / 'not-this-book.md', 'GLOBAL_SKILL_SENTINEL')
        self.original = st.read_project(self.id)

    def data(self):
        return backup.backup_book(self.id)[2]

    def test_roundtrip_keeps_cyrillic_canon_notes_history_and_project_skill(self):
        name, mime, blob = backup.backup_book(self.id)
        self.assertIn('Февраль', name)
        self.assertEqual(mime, 'application/zip')
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn('book/skills/atmosphere.md', archive.namelist())
            self.assertIn('book/recovery/saved-draft.json', archive.namelist())
            data = b''.join(archive.read(n) for n in archive.namelist())
            for label in (b'CACHE_PLACEHOLDER', b'SYNTHETIC_CREDENTIAL_SENTINEL', b'GLOBAL_SKILL_SENTINEL'):
                self.assertNotIn(label, data)
        restored = backup.restore_copy(blob)
        new = restored['project']
        self.assertNotEqual(new['id'], self.id)
        self.assertEqual(len(restored['projects']), 2)
        for field in ('title', 'idea', 'scenes', 'notes', 'bible', 'canon'):
            self.assertEqual(new[field], self.original[field])
        self.assertEqual(st.read_snapshot(new['id'], self.snap)['project']['id'], new['id'])
        self.assertEqual(st.read_snapshot(new['id'], self.snap)['meta']['label'], 'Вход в архив')
        self.assertEqual((st.project_dir(new['id']) / 'skills' / 'atmosphere.md').read_text('utf-8'), '# Эффект тишины\n\nСлушай место.\n')
        self.assertEqual(st.read_project(self.id), self.original)

    def test_plain_publishing_zip_and_interrupted_upload_do_not_create_books(self):
        for invalid in (b'unfinished backup', self.data()[:90], export_book(self.original, 'bundle')[2]):
            with self.subTest(bytes=len(invalid)), self.assertRaises(backup.BackupInvalid):
                backup.restore_copy(invalid)
        self.assertEqual([x['id'] for x in st.list_projects()], [self.id])
        self.assertFalse(list((self.root / 'projects').glob('.restoring-*')))

    def test_unsupported_schema_and_corrupted_book_are_rejected_atomically(self):
        good = self.data()
        for key, value in (('studio-backup.json', '{"format":"ai-literary-studio-project","version":2}'), ('book/project.json', '{"id":"fresh","schema_version":1}')):
            buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(good)) as old, zipfile.ZipFile(buf, 'w') as new:
                for name in old.namelist():
                    new.writestr(name, old.read(name) if name != key else value)
            with self.assertRaises(backup.BackupInvalid):
                backup.restore_copy(buf.getvalue())
        self.assertEqual(len(st.list_projects()), 1)

    def test_backup_sizes_and_disk_failure_leave_original_unchanged(self):
        blob = self.data()
        with patch.object(backup, 'MAX_ARCHIVE', 64):
            with self.assertRaises(OverflowError):
                backup.backup_book(self.id)
            with self.assertRaises(OverflowError):
                backup.restore_copy(blob)
        with patch.object(backup.os, 'rename', side_effect=OSError('synthetic disk I/O failure')):
            with self.assertRaises(OSError):
                backup.restore_copy(blob)
        self.assertEqual(st.read_project(self.id), self.original)
        self.assertEqual(len(st.list_projects()), 1)
        self.assertFalse(list((self.root / 'projects').glob('.restoring-*')))
        with patch.object(api, 'view', side_effect=ValueError('synthetic book validation failure')):
            with self.assertRaises(backup.BackupInvalid):
                backup.restore_copy(blob)
        self.assertEqual(len(st.list_projects()), 1)
        self.assertFalse(list((self.root / 'projects').glob('.restoring-*')))

    def test_import_of_branch_does_not_link_it_to_original(self):
        branch = api.handle('branch_project', {'project_id': self.id, 'title': 'Альтернатива'})['project']
        self.assertEqual(branch['branch']['parent_id'], self.id)
        restored = backup.restore_copy(backup.backup_book(branch['id'])[2])['project']
        self.assertNotIn('branch', restored)
        self.assertEqual(restored['title'], 'Альтернатива')

    def test_slow_compression_does_not_lock_author_edits(self):
        entered, release = threading.Event(), threading.Event()
        original_zip_info = backup._zip_info
        def hold(value):
            if value == backup.MARKER:
                entered.set()
                if not release.wait(5):
                    raise RuntimeError('compression fixture timeout')
            return original_zip_info(value)
        with patch.object(backup, '_zip_info', side_effect=hold), ThreadPoolExecutor(max_workers=2) as pool:
            copying = pool.submit(self.data)
            try:
                self.assertTrue(entered.wait(2))
                editing = pool.submit(api.handle, 'save_scene', {'project_id':self.id,'scene_id':self.scene,'text':'Независимая новая строка.'})
                self.assertEqual(editing.result(timeout=2)['project']['scenes'][0]['text'],'Независимая новая строка.')
            finally:
                release.set()
            archived = copying.result(timeout=4)
        self.assertEqual(backup.restore_copy(archived)['project']['scenes'][0]['text'], self.original['scenes'][0]['text'])

    def test_slow_restore_validation_does_not_lock_author_edits(self):
        entered, release = threading.Event(), threading.Event()
        real_validate = backup._validate_stage
        archived = self.data()
        def hold(*values):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('restore fixture timeout')
            return real_validate(*values)
        with patch.object(backup, '_validate_stage', side_effect=hold), ThreadPoolExecutor(max_workers=2) as pool:
            restoring = pool.submit(backup.restore_copy, archived)
            try:
                self.assertTrue(entered.wait(2))
                editing = pool.submit(api.handle, 'save_scene', {'project_id':self.id,'scene_id':self.scene,'text':'Оригинал всё ещё доступен для записи.'})
                self.assertNotEqual(editing.result(timeout=2)['project']['scenes'][0]['text'], self.original['scenes'][0]['text'])
            finally:
                release.set()
            restored = restoring.result(timeout=4)['project']
        self.assertNotEqual(restored['id'],self.id)
        self.assertEqual(restored['scenes'][0]['text'],self.original['scenes'][0]['text'])


if __name__ == '__main__':
    unittest.main()
