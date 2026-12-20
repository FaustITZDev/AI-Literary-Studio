from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import struct
import tempfile
import zipfile
import zlib
from pathlib import Path

from core import storage as st
from .model import filename

MAX_ARCHIVE = 48 * 1024**2
MAX_EXPANDED = 160 * 1024**2
MAX_MEMBER = 32 * 1024**2
MAX_ENTRIES = 24_000
MIME = 'application/zip'
MARKER = 'studio-backup.json'
BOOK_ROOT = 'book/'
FIXED = ('project.json', 'canon.json', 'notes/author.md', 'notes/story-bible.md')
FOLDERS = ('scenes', 'skills', 'history', 'history/objects', 'recovery', 'recovery_events', 'cover')
MAX_COVER_STORAGE = 32 * 1024**2
MAX_COVER_COUNT = 20
OBJECT_ID = re.compile(r'[a-f0-9]{64}\Z')


class BackupInvalid(ValueError):
    pass


def allowed(name: str) -> bool:
    if name in FIXED:
        return True
    folder, _, part = name.rpartition('/')
    stem, _, ext = part.rpartition('.')
    if folder == 'cover':
        return ext in ('png', 'jpg') and bool(OBJECT_ID.fullmatch(stem))
    if folder == 'history/objects':
        return ext == 'json' and bool(OBJECT_ID.fullmatch(stem))
    if (folder, ext) not in {('scenes', 'md'), ('skills', 'md'), ('history', 'json'), ('recovery', 'json'), ('recovery_events', 'json')}:
        return False
    try:
        return st.ident(stem) == stem
    except ValueError:
        return False


def member_limit(name: str) -> int:
    if name == MARKER:
        return 4096
    if name.startswith('scenes/'):
        return 8_100_000
    if name.startswith('skills/'):
        return 131_072
    if name.startswith('recovery/'):
        return 14 * 1024**2
    if name.startswith('recovery_events/'):
        return 8 * 1024**2
    if name.startswith('cover/'):
        return 5 * 1024**2
    return MAX_MEMBER


def _unique(names):
    if len(names) != len({n.casefold() for n in names}) or len(names) > MAX_ENTRIES:
        raise BackupInvalid()


def _byte_limit(size: int, maximum: int):
    if not 0 <= size <= maximum:
        raise OverflowError('project archive size limit')


def _content_paths(base: Path):
    for name in FIXED:
        yield name, st.safe_child(base, *name.split('/'))
    for folder in FOLDERS:
        path = st.safe_child(base, *folder.split('/'))
        if not path.is_dir():
            continue
        for f in path.iterdir():
            name = folder + '/' + f.name
            if allowed(name):
                path = st.safe_child(base, *name.split('/'))
                if not path.is_file():
                    raise BackupInvalid()
                yield name, path


def _zip_info(name):
    info = zipfile.ZipInfo(name, (2000, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED if name.startswith(BOOK_ROOT + 'cover/') else zipfile.ZIP_DEFLATED
    info.create_system = 0
    return info


def backup_book(project_id):
    with tempfile.TemporaryFile() as staging:
        indices = []
        with st.MUTEX:
            p = st.read_project(st.ident(project_id))
            title = p['title']
            active = p.get('cover')
            del p
            files = sorted(_content_paths(st.project_dir(project_id)))
            _unique([name for name, _ in files])
            cover_names = {name for name, _ in files if name.startswith('cover/')}
            if len(cover_names)>MAX_COVER_COUNT:
                raise OverflowError('cover history file count')
            active_name = _cover_reference(active)
            if active_name and 'cover/'+active_name not in cover_names:
                raise BackupInvalid()
            cover_bytes = total = 0
            for name, path in files:
                before = path.stat()
                cap = member_limit(name)
                _byte_limit(before.st_size, cap)
                digest = hashlib.sha256() if name in cover_names else None
                offset = staging.tell()
                with path.open('rb') as src:
                    copied = 0
                    while data := src.read(65536):
                        copied += len(data)
                        total += len(data)
                        _byte_limit(copied, cap)
                        _byte_limit(total, MAX_EXPANDED)
                        if digest is not None:
                            digest.update(data)
                            cover_bytes += len(data)
                            _byte_limit(cover_bytes, MAX_COVER_STORAGE)
                        staging.write(data)
                after = path.stat()
                if digest is not None and digest.hexdigest()!=path.stem:
                    raise BackupInvalid()
                if (copied, before.st_mtime_ns) != (before.st_size, after.st_mtime_ns) or copied != after.st_size:
                    raise BackupInvalid()
                indices.append((name, offset, copied))
        capture = io.BytesIO()
        with zipfile.ZipFile(capture, 'w') as archive:
            archive.writestr(_zip_info(MARKER), st.dump({'format': 'ai-literary-studio-project', 'version': 1}))
            for name, offset, remaining in indices:
                staging.seek(offset)
                with archive.open(_zip_info(BOOK_ROOT + name), 'w') as dest:
                    while remaining:
                        data = staging.read(min(65536, remaining))
                        if not data:
                            raise BackupInvalid()
                        dest.write(data)
                        remaining -= len(data)
                        _byte_limit(capture.tell(), MAX_ARCHIVE)
        _byte_limit(capture.tell(), MAX_ARCHIVE)
        return filename(title, fallback='Project') + ' - Studio backup.zip', MIME, capture.getvalue()


def _check_zip(z: zipfile.ZipFile):
    items = z.infolist()
    _unique([i.filename for i in items])
    names = {i.filename for i in items}
    if MARKER not in names or not {BOOK_ROOT + n for n in FIXED} <= names:
        raise BackupInvalid()
    cover_count = covers_bytes = total = 0
    for info in items:
        if info.orig_filename != info.filename or info.is_dir():
            raise BackupInvalid()
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind not in (0, stat.S_IFREG) or info.flag_bits & 1 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise BackupInvalid()
        if info.filename == MARKER:
            name = MARKER
        elif info.filename.startswith(BOOK_ROOT) and allowed(name := info.filename[len(BOOK_ROOT):]):
            pass
        else:
            raise BackupInvalid()
        _byte_limit(info.file_size, member_limit(name))
        total += info.file_size
        _byte_limit(total, MAX_EXPANDED)
        if name.startswith('cover/'):
            covers_bytes += info.file_size
            cover_count += 1
            _byte_limit(covers_bytes, MAX_COVER_STORAGE)
            if cover_count>MAX_COVER_COUNT:
                raise OverflowError('cover history file count')
    marker = json.loads(z.read(MARKER).decode('utf-8-sig'))
    if marker != {'format': 'ai-literary-studio-project', 'version': 1}:
        raise BackupInvalid()
    return [i for i in items if i.filename != MARKER]


def _cover_reference(meta):
    if meta is None:
        return None
    if not isinstance(meta,dict) or meta.get('kind')!='custom':
        raise BackupInvalid()
    sha,ext=meta.get('sha256'),meta.get('extension')
    if not isinstance(sha,str) or not OBJECT_ID.fullmatch(sha) or ext not in ('png','jpg'):
        raise BackupInvalid()
    return sha+'.'+ext


def _validate_stage(stage: Path, new_id: str):
    manifest_path = stage / 'project.json'
    manifest = st.read_json(manifest_path)
    if not isinstance(manifest, dict) or type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 1:
        raise BackupInvalid()
    old_id = st.ident(manifest.get('id'))
    st.string(manifest.get('title'), 400, True)
    if manifest.get('language', 'ru') not in ('ru', 'en'):
        raise BackupInvalid()
    seen = set()
    for group in ('scenes', 'archived_scenes'):
        entries = manifest.get(group, [] if group != 'scenes' else None)
        if not isinstance(entries, list) or len(entries) > st.MAX_RECORDS:
            raise BackupInvalid()
        for record in entries:
            if not isinstance(record, dict):
                raise BackupInvalid()
            sid = st.ident(record.get('id'))
            if sid.casefold() in seen:
                raise BackupInvalid()
            seen.add(sid.casefold())
            st.string(record.get('title'), 400, True)
            st.label(record.get('volume')); st.label(record.get('chapter'))
            if record.get('status') not in st.SCENE_STATES:
                raise BackupInvalid()
            st.string(st.read_text(stage / 'scenes' / (sid + '.md'), member_limit('scenes/')))
    for path in ('notes/author.md', 'notes/story-bible.md'):
        st.read_text(stage / path, MAX_MEMBER)
    if not isinstance(st.read_json(stage / 'canon.json'), list):
        raise BackupInvalid()
    from core.covers import validate_assets
    cover_assets = validate_assets(stage,manifest) or {}
    objects = set()
    for p in (stage / 'history' / 'objects').glob('*.json'):
        value = st.read_json(p)
        if st.digest(['snapshot-object-v2', value]) != p.stem:
            raise BackupInvalid()
        objects.add(p.stem)
    for p in (stage / 'history').glob('*.json'):
        doc = st.read_json(p)
        if not isinstance(doc, dict) or st.ident(doc['meta']['id']) != p.stem:
            raise BackupInvalid()
        if doc.get('format') == 2:
            head, lists, values = (doc.get(x) for x in ('head', 'lists', 'values'))
            base_lists = {'scenes', 'proposals', 'canon', 'summaries'}
            if not isinstance(lists, dict) or not (base_lists <= set(lists) <= base_lists | {'archived_scenes'}) or not isinstance(values, dict) or set(values) != {'notes', 'bible'}:
                raise BackupInvalid()
            for refs in lists.values():
                if not isinstance(refs, list) or any(not isinstance(oid, str) or oid not in objects for oid in refs):
                    raise BackupInvalid()
            if any(not isinstance(oid, str) or oid not in objects for oid in values.values()):
                raise BackupInvalid()
        else:
            head = doc.get('project')
        if not isinstance(head, dict) or head.get('id') != old_id:
            raise BackupInvalid()
        ref = _cover_reference(head.get('cover'))
        if ref:
            info = cover_assets.get(ref)
            if not (stage/'cover'/ref).is_file() or (info and any(head['cover'].get(k)!=v for k,v in info.items())):
                raise BackupInvalid()
        head['id'] = new_id
        head.pop('branch', None)
        st.atomic(p, st.dump(doc))
    for p in (stage / 'recovery').glob('*.json'):
        d = st.read_json(p)
        if not isinstance(d, dict) or st.ident(d['id']) != p.stem or st.ident(d['scene_id']).casefold() not in seen:
            raise BackupInvalid()
        st.string(d['text'])
    manifest['id'] = new_id
    manifest['updated_at'] = st.now()
    manifest.pop('branch', None)
    for run in manifest.get('workflows', []):
        if run.get('status') == 'generating':
            run['status'] = 'paused'
    st.atomic(manifest_path, st.dump(manifest))


def restore_copy(blob: bytes):
    _byte_limit(len(blob), MAX_ARCHIVE)
    if len(blob) < 22 or blob[-22:-18] != b'PK\x05\x06':
        raise BackupInvalid()
    disk, start, here, total, central_size, central_offset, comment = struct.unpack('<HHHHIIH', blob[-18:])
    if disk or start or here != total or comment or total > MAX_ENTRIES or central_offset + central_size != len(blob) - 22:
        raise BackupInvalid()
    parent = st.safe_child(st.home(), 'projects')
    parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='.restoring-', dir=parent) as tmp, zipfile.ZipFile(io.BytesIO(blob)) as archive:
            infos = _check_zip(archive)
            stage = Path(tmp) / 'book'
            stage.mkdir()
            for info in infos:
                name = info.filename[len(BOOK_ROOT):]
                dest = st.safe_child(stage, *name.split('/'))
                dest.parent.mkdir(parents=True, exist_ok=True)
                read = 0
                with archive.open(info) as src, dest.open('xb') as dst:
                    while data := src.read(65536):
                        read += len(data)
                        _byte_limit(read, info.file_size)
                        dst.write(data)
                    if read != info.file_size:
                        raise BackupInvalid()
                    dst.flush()
                    os.fsync(dst.fileno())
            new_id = st.uid()
            _validate_stage(stage, new_id)
            for directory in (*[p for p in stage.rglob('*') if p.is_dir()], stage):
                st.fsync_dir(directory)
            with st.MUTEX:
                target = st.project_dir(new_id)
                if target.exists():
                    raise FileExistsError()
                os.rename(stage, target)
                try:
                    from core.api import view
                    outcome = {'project': view(st.read_project(new_id)), 'projects': st.list_projects()}
                except Exception:
                    os.rename(target, stage)
                    st.fsync_dir(parent)
                    raise
                st.fsync_dir(parent)
    except (ValueError, KeyError, TypeError, RecursionError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error) as exc:
        if isinstance(exc, BackupInvalid):
            raise
        raise BackupInvalid() from None
    except FileNotFoundError:
        raise BackupInvalid() from None
    return outcome
