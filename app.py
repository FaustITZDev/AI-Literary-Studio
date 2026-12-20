from __future__ import annotations

import argparse
import contextlib
import hmac
import http.client
import io
import json
import os
import platform
import re
import secrets
import selectors
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = '1.4.0'
RELEASE_CHANNEL = '1.4 RC2'
ROOT = Path(__file__).resolve().parent
FILES = {'/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/i18n.js': 'i18n.js',
         '/studio.js': 'studio.js', '/tools.js': 'tools.js', '/workspace.js': 'workspace.js',
         '/controller.js': 'controller.js', '/workbench.js': 'workbench.js', '/workbench.css': 'workbench.css',
         '/styles.css': 'styles.css', '/workspace.css': 'workspace.css', '/cover.svg': 'cover.svg',
         '/quill.svg': 'quill.svg', '/faustitzdev.png': 'faustitzdev.png', '/edition.css': 'edition.css',
         '/connections.js': 'connections.js', '/library.js': 'library.js', '/manuscript.js': 'manuscript.js'}
MIME = {'html': 'text/html', 'js': 'text/javascript', 'css': 'text/css', 'svg': 'image/svg+xml', 'png': 'image/png'}
MAX_BODY = 9 * 1024**2
MAX_ARCHIVE = 48 * 1024**2
MAX_TICKET_TOTAL = 4 * MAX_ARCHIVE
SPOOL_MEMORY = 1024**2
VIEW_GRACE = 180
VIEWLESS_GRACE = 18
STALE_VIEW = 20 * 60
DETACHED_JOB_POLL = 10
MAX_STATIC = 4 * 1024**2
LAUNCH_CONFIRM_SECONDS = 9
PORTABLE_FLAG = 'Portable library available.txt'
INSTALL_FLAG = 'Installed workspace policy.txt'
WORKSPACE_MODE = None
SHELL = b"""'use strict';(()=>{
const token=document.querySelector('meta[name=studio-session]').content;
const id=crypto.randomUUID(); window.studioShell=Object.freeze({id});
let seq=0, timer, active=false, last=0;
const send=(kind)=>{last=performance.now();return fetch('/api/shell_'+kind,{method:'POST',headers:{'Content-Type':'application/json','X-Studio-Session':token},body:JSON.stringify({id,seq:++seq}),keepalive:true}).catch(()=>{});};
const arm=()=>{clearTimeout(timer);if(active)timer=setTimeout(beat,document.hidden?240000:90000);};
const beat=()=>{if(!active)return;send('here');arm();};
const enter=()=>{if(active)return;active=true;beat();};
const leave=()=>{if(!active)return;active=false;clearTimeout(timer);send('left');};
enter(); window.addEventListener('pageshow',enter);
window.addEventListener('pagehide',leave);
document.addEventListener('visibilitychange',()=>{
 if(!active)return;
 if(!document.hidden && performance.now()-last>2500)beat();else arm();
});
})();"""
CSP = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'; object-src 'none'"
MESSAGES = {
    'forbidden': ('Сессия не принята. Заново откройте студию.', 'Session not accepted. Reopen Studio.'),
    'missing': ('Не найдено или срок ссылки истёк.', 'Not found, or the download ticket expired.'),
    'invalid': ('Проверьте параметры запроса.', 'Check the request values.'),
    'internal': ('Операция не завершена. Проверьте проект и место на диске.', 'Operation failed. Check project data and disk space.'),
    'budget': ('Запрос превышает лимит. Проверьте бюджет и оценку.', 'Request exceeds a limit. Review your budget and estimate.'),
    'conflict': ('Данные изменились. Проверьте актуальную версию и повторите действие.', 'The data changed. Review the current revision and try again.'),
    'draft_changed': ('Более новая правка не перезаписана. Откройте восстановление и сравните копии.', 'The newer edit was not overwritten. Open Recovery to compare copies.'),
    'context_changed': ('Контекст изменился. Проверьте новый состав перед отправкой.', 'The context changed. Review the current payload before sending.'),
    'jobs_busy': ('Сейчас выполняются два запроса к моделям. Дождитесь ответа или остановите один.', 'Two model requests are running. Wait for one or stop it.'),
    'provider_auth': ('Провайдер не принял ключ или учётную запись. Проверьте доступ и название модели.', 'The provider did not accept the credentials or account. Check access and the model name.'),
    'provider_rate_limit': ('Провайдер временно ограничил запросы. Подождите перед повтором.', 'The provider is rate limiting this connection. Wait before retrying.'),
    'provider_connect': ('Соединение прервалось. Проверьте адрес. Уже отправленный запрос может быть платным.', 'The connection did not finish. Check the endpoint; a sent cloud request may still be billed.'),
    'provider_echo': ('Модель повторила инструкции вместо художественного текста. Рукопись не изменена и предложение не создано.', 'The model repeated instructions instead of writing prose. No editable proposal was created and the manuscript was not changed.'),
    'provider_incomplete': ('Модель не завершила ответ. Незавершённый текст не стал предложением для рукописи.', 'The model stopped before completing the response. No editable proposal was created.'),
    'provider': ('Проверьте подключение, модель и настройки провайдера.', 'Check your connection, model and provider settings.'),
    'consent': ('Подтвердите отправку выбранного контекста в облако.', 'Confirm sending the selected context to the cloud.'),
    'too_large': ('Объём превышает предел. Для публикации попробуйте экспорт одного тома.', 'The size limit was reached. For publication, try exporting one volume.'),
    'empty_export': ('С выбранными фильтрами нет сцен для экспорта.', 'No scenes match the export filters.'),
    'unsupported_glyphs': ('Шрифт PDF не содержит некоторых знаков рукописи. Для сохранения символов выберите EPUB, DOCX или TXT.', 'The PDF font does not cover every character in this manuscript. Use EPUB, DOCX or TXT to retain the characters.'),
    'backup_invalid': ('Архив не является целой поддерживаемой копией проекта Студии. Библиотека не изменена.', 'This archive is not an intact, supported Studio project backup. The library was not changed.'),
    'backup_limit': ('Копия превышает безопасный предел размера. Закройте Студию и скопируйте папку проекта целиком.', 'The backup exceeds the safe size limit. Close Studio and copy the entire project folder instead.'),
    'cover_busy': ('Студия уже обрабатывает обложки. Повторите действие через несколько секунд.', 'Studio is already processing cover artwork. Try again in a few seconds.'),
    'cover_unavailable': ('Назначенная обложка не читается. Выберите её заново или экспортируйте без изображения.', 'The assigned cover cannot be read. Assign it again or export without artwork.'),
    'cover_invalid': ('Выберите неподвижное изображение PNG или JPEG размером до 5 МиБ. Проверьте формат и размер.', 'Choose a still PNG or JPEG up to 5 MiB. Check the image format and dimensions.'),
    'publication_busy': ('Студия уже готовит файл или восстанавливает книгу. Дождитесь окончания и повторите.', 'Studio is already preparing a file or restoring a book. Wait for it to finish and retry.'),
    'exit_busy': ('Студия ещё занята. Дождитесь сохранения или остановите обработку и повторите выход.', 'Studio is still working. Wait for saving or stop the operation, then exit again.'),
    'exit_windows': ('Закройте остальные окна Студии, чтобы не потерять несохранённый текст, и повторите выход.', 'Close the other Studio windows to protect unsaved text, then exit again.'),
    'closing': ('Студия закрывается. Для нового сеанса запустите приложение.', 'Studio is closing. Launch the application for a new session.'),
    'opening_folder': ('Не удалось открыть папку проекта. Откройте показанный путь вручную.', 'Could not open the data folder. Open the displayed path manually.'),
}
STARTUP = {
    'startup-assets': ('Файлы программы неполные. Распакуйте весь архив или запустите установщик заново.', 'Program files are incomplete. Extract the entire archive or run setup again.'),
    'startup-data': ('Папка данных недоступна для записи. Книги не были удалены.', 'Cannot write to the data folder. No books were removed.'),
    'startup-portable': ('Папка рядом с переносной Студией недоступна для записи. Перенесите распакованную копию в доступную папку. Студия не переключилась на другую библиотеку.', 'Cannot write beside this portable copy. Move the entire extracted folder to a writable disk. Studio did not open a different library.'),
    'startup-location': ('Выберите отдельную папку на компьютере или локальном USB-диске, вне установленной программы и без сетевого пути.', 'Choose a separate folder on this computer or a local USB drive, outside the installed program and not on a network share.'),
    'startup-mode': ('Изолированный переносной запуск доступен из portable ZIP. Распакуйте его и откройте указанный ярлык.', 'Portable library mode is available in the portable ZIP. Extract that bundle and use its launcher.'),
    'startup-updating': ('Файлы программы сейчас обновляются или используются другой библиотекой. Завершите другую копию и попробуйте снова.', 'Program files are updating or in use by another library. Close the other instance and try again.'),
    'startup-loopback': ('Не удалось открыть локальную сессию. Проверьте ограничения доступа к 127.0.0.1.', 'Could not open a local session. Check policy restrictions for 127.0.0.1.'),
    'startup-busy': ('Другая копия Студии закрывается, устанавливается или не отвечает. Подождите и запустите ярлык ещё раз.', 'Another copy is exiting, updating, or not responding. Wait and open the shortcut again.'),
    'startup-browser': ('Браузер не открыл рабочее окно. Нажмите Ctrl+C, чтобы скопировать это сообщение, и вставьте указанный локальный адрес в современный браузер.', 'The browser did not open a workspace. Press Ctrl+C to copy this message, then paste the local address below into a modern browser.'),
    'startup-platform': ('Эта сборка рассчитана на Windows 10/11 x64.', 'This edition requires Windows 10/11 x64.'),
    'startup-unknown': ('Не удалось запустить Студию. Откройте «Studio diagnostics.cmd» рядом с программой.', 'Studio could not start. Open “Studio diagnostics.cmd” beside the application.'),
}


class ShellError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def home():
    from core.storage import home as storage_home
    return storage_home()


def workspace_mode():
    if WORKSPACE_MODE is not None:
        return WORKSPACE_MODE
    return 'custom' if os.environ.get('AI_LITERARY_STUDIO_HOME') or os.environ.get('ALS_HOME') else 'default'


def current_startup_record():
    try:
        f = home() / 'startup-diagnostic.json'
        if f.is_symlink() or f.stat().st_size > 8192:
            return {}
        obj = json.loads(f.read_text('ascii'))
    except (OSError, ValueError):
        return {}
    if not isinstance(obj, dict) or obj.get('version') != VERSION:
        return {}
    allowed_status = set(STARTUP) | {'ready'}
    allowed_modes = {'app-window', 'default-browser', 'headless'}
    code, route = obj.get('startup_code'), obj.get('launch_route')
    return {'last_launch': code if isinstance(code, str) and code in allowed_status else 'unknown',
            'launch_route': route if isinstance(route, str) and route in allowed_modes else 'unknown'}


def diagnostic_report(code=None, *, include_history=True):
    value = {'version': VERSION, 'system': platform.system(), 'release': platform.release(),
             'architecture': platform.machine(), 'python': platform.python_version(), 'release_channel': RELEASE_CHANNEL,
             'bindings': 'IPv4 loopback only', 'startup_code': code or 'ready',
             'workspace_mode': workspace_mode(), 'app_window_browser_found': bool(browser_executables())}
    if include_history:
        value.update(current_startup_record())
    return value


def persist_diagnostic(code, route=None):
    try:
        from core.storage import atomic
        data = diagnostic_report(code, include_history=False) | {'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
        if route:
            data['launch_route'] = route
        atomic(home() / 'startup-diagnostic.json', json.dumps(data, ensure_ascii=True, indent=2) + '\n')
    except (OSError, ImportError, ValueError):
        pass


def map_error(exc):
    if isinstance(exc, ShellError):
        return exc.status, exc.code
    from core import errors
    code = getattr(exc, 'code', None)
    status = getattr(exc, 'http_status', None)
    if isinstance(code, str) and code in errors.MESSAGES and code in MESSAGES and type(status) is int and status in (404, 409, 422):
        return status, code
    from exports.recovery import BackupInvalid
    from exports.pdf import UnsupportedGlyphs
    if isinstance(exc, BackupInvalid):
        return 422, 'backup_invalid'
    if isinstance(exc, UnsupportedGlyphs):
        return 422, 'unsupported_glyphs'
    if isinstance(exc, OverflowError):
        return 413, 'too_large'
    if isinstance(exc, (FileNotFoundError, KeyError)):
        return 404, 'missing'
    m = str(exc).lower()
    for key, words in [('conflict', ('stale', 'conflict', 'has changed', 'changed since', 'revision mismatch')),
                       ('consent', ('consent', 'confirm')), ('budget', ('cost limit', 'budget', 'token limit', 'spending')),
                       ('provider', ('provider', 'endpoint', 'credential', 'model', 'rate limit')),
                       ('cover_invalid', ('cover image', 'cover dimensions', 'animated covers', 'indicated cover type')),
                       ('empty_export', ('no scenes match',))]:
        if any(w in m for w in words):
            return (409 if key == 'conflict' else 422), key
    return (422, 'invalid') if isinstance(exc, (ValueError, TypeError, RecursionError)) else (500, 'internal')


class Download:
    def __init__(self, name, mime, blob):
        self.name, self.mime, self.size = name, mime, len(blob)
        self.expires = time.monotonic() + 300
        self.readers = 0
        self.guard = threading.Lock()
        if self.size <= SPOOL_MEMORY:
            self.file = io.BytesIO(blob)
        else:
            self.file = tempfile.TemporaryFile(mode='w+b')
            try:
                self.file.write(blob)
            except BaseException:
                self.file.close()
                raise

    def read_at(self, offset, count):
        with self.guard:
            self.file.seek(offset)
            return self.file.read(count)


class Tickets:
    def __init__(self):
        self.entries = {}
        self.lock = threading.Lock()

    def discard(self, key):
        self.entries.pop(key).file.close()

    def expire(self):
        now = time.monotonic()
        for key in [k for k, item in self.entries.items() if not item.readers and item.expires <= now]:
            self.discard(key)

    def put(self, name, mime, blob):
        if len(blob) > MAX_ARCHIVE:
            raise OverflowError()
        with self.lock:
            self.expire()
            while len(self.entries) >= 5 or sum(e.size for e in self.entries.values()) + len(blob) > MAX_TICKET_TOTAL:
                old = next((k for k, v in self.entries.items() if not v.readers), None)
                if old is None:
                    raise ShellError(409, 'publication_busy')
                self.discard(old)
            key = secrets.token_urlsafe(27)
            self.entries[key] = Download(name, mime, blob)
        return {'filename': name, 'mime': mime, 'download_url': '/download/' + key, 'size': len(blob)}

    def get(self, key):
        with self.lock:
            self.expire()
            return self.entries.get(key)

    @contextlib.contextmanager
    def lease(self, key):
        with self.lock:
            self.expire()
            entry = self.entries.get(key)
            if entry:
                entry.readers += 1
                entry.expires = time.monotonic() + 300
        try:
            yield entry
        finally:
            if entry:
                with self.lock:
                    entry.readers -= 1

    def close(self):
        with self.lock:
            for key in list(self.entries):
                self.discard(key)


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 24

    def __init__(self, handler=None, ui_dir=None, busy=None):
        if handler is None:
            from core import api
            handler, busy = api.handle, getattr(api, 'has_active_jobs', lambda: False)
        self.dispatch = handler
        self.busy = busy or (lambda: False)
        self.ui_dir = Path(ui_dir or ROOT / 'ui')
        self.session = secrets.token_urlsafe(32)
        self.identity = secrets.token_urlsafe(24)
        self.tickets = Tickets()
        self.guard = threading.RLock()
        self.lifecycle = threading.Condition(self.guard)
        self.running_loop = threading.Lock()
        self.loop_done = threading.Event()
        self.loop_stop = threading.Event()
        self.wake_read = self.wake_write = None
        self.static_guard = threading.Lock()
        self.static_cache = {}
        self.slots = threading.BoundedSemaphore(32)
        self.publication = threading.Lock()
        self.artwork = threading.BoundedSemaphore(2)
        self.views = {}
        self.view_sequences = {}
        self.first_window = threading.Event()
        self.active = self.work_in_flight = 0
        self.started = self.last = time.monotonic()
        self.seen = self.closing = False
        super().__init__(('127.0.0.1', 0), Handler)
        try:
            self.wake_read, self.wake_write = socket.socketpair()
            self.wake_read.setblocking(False)
            self.wake_write.setblocking(False)
        except OSError:
            self.server_close()
            raise
        self.host = f'127.0.0.1:{self.server_port}'
        self.origin = 'http://' + self.host

    def process_request(self, request, address):
        if not self.slots.acquire(False):
            request.close()
            return
        request.settimeout(15)
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def server_close(self):
        with self.lifecycle:
            self.closing = True
            self.lifecycle.notify_all()
        try:
            super().server_close()
        finally:
            self.tickets.close()
            for sock in (self.wake_read, self.wake_write):
                if sock is not None:
                    sock.close()

    def serve_forever(self, poll_interval=None):
        if not self.running_loop.acquire(False):
            raise RuntimeError('Studio serve loop is already running.')
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(self, selectors.EVENT_READ, 'requests')
                selector.register(self.wake_read, selectors.EVENT_READ, 'shutdown')
                while not self.loop_stop.is_set():
                    for key, _ in selector.select():
                        if self.loop_stop.is_set():
                            break
                        if key.data == 'requests':
                            self._handle_request_noblock()
        finally:
            self.loop_done.set()
            self.running_loop.release()

    def shutdown(self):
        self.loop_stop.set()
        with contextlib.suppress(OSError):
            if self.wake_write is not None:
                self.wake_write.send(b'x')
        if self.running_loop.locked():
            self.loop_done.wait()

    def static(self, name):
        with self.static_guard:
            if name in self.static_cache:
                return self.static_cache[name]
            path = self.ui_dir / name
            with path.open('rb') as asset:
                data = asset.read(MAX_STATIC + 1)
            if len(data) > MAX_STATIC:
                raise OSError('Static asset exceeds package limit.')
            if name == 'index.html':
                if data.count(b'__STUDIO_SESSION__') != 1 or b'</head>' not in data:
                    raise ShellError(500, 'internal')
                data = data.replace(b'__STUDIO_SESSION__', self.session.encode())
                data = data.replace(b'</head>', b'<script defer src="/shell.js"></script></head>', 1)
            self.static_cache[name] = data
            return data

    def handle_error(self, request, address):
        pass

    def housekeeping(self, now):
        for old in [key for key, heartbeat in self.views.items() if now - heartbeat >= STALE_VIEW]:
            del self.views[old]
        for old in [key for key, (_, when) in self.view_sequences.items() if now - when >= STALE_VIEW]:
            del self.view_sequences[old]
        with self.tickets.lock:
            self.tickets.expire()

    def idle(self, now):
        return not (self.active or self.busy() or (not self.seen and now - self.started < VIEW_GRACE)
                    or self.views or now - self.last < VIEWLESS_GRACE)

    def _next_deadline(self, now, auto_quit):
        deadlines = [x + STALE_VIEW for x in self.views.values()]
        deadlines.extend(when + STALE_VIEW for _, when in self.view_sequences.values())
        with self.tickets.lock:
            deadlines.extend(t.expires for t in self.tickets.entries.values() if not t.readers)
        if auto_quit and not self.active and not self.views:
            base_deadline = self.last + VIEWLESS_GRACE
            if not self.seen:
                base_deadline = max(base_deadline, self.started + VIEW_GRACE)
            if base_deadline > now:
                deadlines.append(base_deadline)
            elif self.busy():
                deadlines.append(now + DETACHED_JOB_POLL)
            else:
                return now
        return min(deadlines) if deadlines else None

    def lifetime(self, auto_quit=True):
        with self.lifecycle:
            while not self.closing:
                now = time.monotonic()
                self.housekeeping(now)
                deadline = self._next_deadline(now, auto_quit)
                if deadline is not None and deadline <= now:
                    self.closing = True
                    break
                self.lifecycle.wait(None if deadline is None else deadline - now)
            else:
                return
        self.shutdown()

    def view(self, key, enter, sequence=None):
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9-]{20,55}', key):
            raise ValueError()
        if sequence is not None and (type(sequence) is not int or not 1 <= sequence <= 2**32):
            raise ValueError()
        with self.guard:
            if sequence is not None:
                previous, _ = self.view_sequences.get(key, (0, 0))
                if previous >= sequence:
                    return {'ok': True}
                now = time.monotonic()
                self.view_sequences[key] = (sequence, now)
                if len(self.view_sequences) > 96:
                    self.view_sequences.pop(min(self.view_sequences, key=lambda x: self.view_sequences[x][1]))
            self.seen = True
            self.last = time.monotonic()
            if enter:
                self.first_window.set()
                self.views[key] = self.last
                if len(self.views) > 32:
                    self.views.pop(min(self.views, key=self.views.get))
            else:
                self.views.pop(key, None)
            self.lifecycle.notify_all()
        return {'ok': True}

    def request_exit(self, own_view):
        with self.lifecycle:
            if self.work_in_flight:
                self.lifecycle.wait_for(lambda: not self.work_in_flight or self.closing, timeout=.35)
            if self.closing:
                raise ShellError(409, 'closing')
            self.housekeeping(time.monotonic())
            own_view = own_view if isinstance(own_view, str) else None
            other_views = set(self.views) - {own_view}
            if len(other_views) > (0 if own_view in self.views else 1):
                raise ShellError(409, 'exit_windows')
            if self.work_in_flight or self.busy():
                raise ShellError(409, 'exit_busy')
            self.closing = True
            self.lifecycle.notify_all()
        timer = threading.Timer(.25, self.shutdown)
        timer.daemon = True
        timer.start()
        return {'ok': True, 'stopping': True}


class Handler(BaseHTTPRequestHandler):
    server_version = 'AI-Literary-Studio'
    sys_version = ''

    def log_message(self, *args):
        pass

    def log_error(self, *args):
        pass

    def _headers(self, status, size, mime, extra):
        self.send_response(status)
        headers = [('Content-Type', mime), ('Content-Length', str(size)), ('Cache-Control', 'no-store'),
                   ('X-Content-Type-Options', 'nosniff'), ('X-Frame-Options', 'DENY'), ('Referrer-Policy', 'no-referrer'),
                   ('Cross-Origin-Resource-Policy', 'same-origin'), ('Cross-Origin-Opener-Policy', 'same-origin'),
                   ('Permissions-Policy', 'camera=(), microphone=(), geolocation=()'), ('Content-Security-Policy', CSP)]
        for key, value in (*headers, *extra):
            self.send_header(key, value)
        self.end_headers()

    def reply(self, status, blob, mime, extra=()):
        with contextlib.suppress(OSError):
            self._headers(status, len(blob), mime, extra)
            if self.command != 'HEAD':
                self.wfile.write(blob)

    def download(self, ticket):
        assert ticket is not None
        fallback = re.sub(r'[^A-Za-z0-9. _-]', '_', ticket.name)
        content_disposition = 'attachment; filename="' + fallback + '"; filename*=UTF-8\'\'' + urllib.parse.quote(ticket.name, safe='')
        extra = [('Content-Disposition', content_disposition), ('Accept-Ranges', 'bytes')]
        start, end, status = 0, ticket.size - 1, 200
        ranges = self.headers.get_all('Range', [])
        if ranges and self.command == 'GET':
            match = re.fullmatch(r'bytes=([0-9]{0,10})-([0-9]{0,10})', ranges[0]) if len(ranges) == 1 else None
            if match and match[1]:
                start = int(match[1])
                if match[2]:
                    end = min(end, int(match[2]))
            elif match and match[2] and int(match[2]) > 0:
                start = max(0, ticket.size - int(match[2]))
            else:
                start = ticket.size
            if start > end:
                return self.reply(416, b'', ticket.mime, (*extra, ('Content-Range', f'bytes */{ticket.size}')))
            status = 206
            extra.append(('Content-Range', f'bytes {start}-{end}/{ticket.size}'))
        try:
            self._headers(status, end - start + 1, ticket.mime, extra)
            if self.command != 'HEAD':
                offset = start
                while offset <= end:
                    chunk = ticket.read_at(offset, min(65536, end + 1 - offset))
                    if not chunk:
                        return
                    self.wfile.write(chunk)
                    offset += len(chunk)
        except (OSError, ValueError):
            return

    def obj(self, body, status=200):
        blob = json.dumps(body, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
        self.reply(status, blob, 'application/json; charset=utf-8')

    def fail(self, status, code):
        en = self.headers.get('Accept-Language', 'ru').lower().startswith('en')
        self.obj({'code': code, 'error': MESSAGES[code][int(en)]}, status)

    def boundary(self, auth=False):
        if self.headers.get_all('Host', []) != [self.server.host]:
            return False
        for key, allowed in [('Origin', (self.server.origin,)), ('Sec-Fetch-Site', ('none', 'same-origin'))]:
            values = self.headers.get_all(key, [])
            if values and (len(values) != 1 or values[0] not in allowed):
                return False
        if auth:
            token = self.headers.get_all('X-Studio-Session', [])
            if len(token) != 1 or not token[0].isascii() or not hmac.compare_digest(token[0], self.server.session):
                return False
        return True

    @contextlib.contextmanager
    def active_request(self, work=True):
        with self.server.guard:
            if self.server.closing:
                raise ShellError(409, 'closing')
            self.server.active += 1
            if work:
                self.server.work_in_flight += 1
        try:
            yield
        finally:
            with self.server.guard:
                self.server.active -= 1
                if work:
                    self.server.work_in_flight -= 1
                self.server.last = time.monotonic()
                self.server.lifecycle.notify_all()

    def do_GET(self):
        if not self.boundary():
            return self.fail(403, 'forbidden')
        if self.path == '/shell-health' and self.command == 'HEAD':
            with self.server.guard:
                status = 409 if self.server.closing else 200
            return self.reply(status, b'', 'text/plain', (('X-Studio-Instance', self.server.identity),))
        if self.path == '/shell.js':
            return self.reply(200, SHELL, 'text/javascript; charset=utf-8')
        if self.path.startswith('/download/'):
            if not self.boundary(True):
                return self.fail(403, 'forbidden')
            try:
                with self.active_request():
                    match = re.fullmatch(r'/download/([A-Za-z0-9_-]{36})', self.path)
                    if not match:
                        return self.fail(404, 'missing')
                    with self.server.tickets.lease(match[1]) as ticket:
                        if not ticket:
                            return self.fail(404, 'missing')
                        return self.download(ticket)
            except ShellError as exc:
                return self.fail(exc.status, exc.code)
        name = FILES.get(self.path)
        if not name:
            return self.fail(404, 'missing')
        try:
            blob = self.server.static(name)
        except OSError:
            return self.fail(404, 'missing')
        except ShellError as exc:
            return self.fail(exc.status, exc.code)
        mime = MIME[name.rsplit('.', 1)[1]]
        self.reply(200, blob, mime + ('; charset=utf-8' if mime.startswith('text/') else ''))

    do_HEAD = do_GET

    def _body(self, binary):
        if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Encoding'):
            raise ShellError(400, 'invalid')
        expect_type = 'application/zip' if binary else 'application/json'
        if self.headers.get_content_type() != expect_type:
            raise ShellError(415, 'backup_invalid' if binary else 'invalid')
        sizes = self.headers.get_all('Content-Length', [])
        if len(sizes) != 1 or not re.fullmatch(r'[0-9]{1,10}', sizes[0]):
            raise ShellError(400, 'invalid')
        size = int(sizes[0])
        if size > (MAX_ARCHIVE if binary else MAX_BODY):
            raise ShellError(413, 'backup_limit' if binary else 'too_large')
        try:
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError()
            if binary:
                return raw
            data = json.loads(raw.decode('utf-8'), parse_constant=reject_constant)
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (ValueError, RecursionError, UnicodeError, OSError):
            raise ShellError(400, 'invalid') from None

    def do_POST(self):
        if not self.boundary(True):
            return self.fail(403, 'forbidden')
        match = re.fullmatch(r'/api/([a-z][a-z0-9_]{0,50})', self.path)
        if not match:
            return self.fail(404, 'missing')
        action = match[1]
        try:
            control = action in ('shell_here', 'shell_left', 'shell_status', 'shell_exit', 'shell_open_data')
            with self.active_request(work=not control):
                if action in ('export_project', 'backup_project', 'restore_project'):
                    if not self.server.publication.acquire(False):
                        raise ShellError(409, 'publication_busy')
                    try:
                        result = self._publish(action, self._body(action == 'restore_project'))
                    finally:
                        self.server.publication.release()
                elif action in ('save_cover', 'get_cover'):
                    if not self.server.artwork.acquire(timeout=1.5):
                        raise ShellError(409, 'cover_busy')
                    try:
                        result = self._dispatch(action, self._body(False))
                        self.obj(result)
                    finally:
                        self.server.artwork.release()
                    return
                else:
                    data = self._body(False)
                    result = self._dispatch(action, data)
                self.obj(result)
        except Exception as exc:
            self.fail(*map_error(exc))

    def _publish(self, action, data):
        from exports import COVER_FORMATS, export_book
        from exports.recovery import backup_book, restore_copy
        if action == 'export_project':
            project = self.server.dispatch('open_project', {'id': data.get('project_id')})['project']
            fmt = data.get('format')
            include = data.get('include_cover', True)
            if type(include) is not bool:
                raise ValueError('Invalid export cover choice.')
            art = None
            meta = project.get('cover')
            if include and isinstance(fmt, str) and fmt.lower() in COVER_FORMATS and isinstance(meta, dict) and meta.get('kind') == 'custom':
                try:
                    from core.covers import active_asset
                    art = active_asset(project, default=False)
                except (OSError, ValueError, TypeError, KeyError):
                    raise ShellError(422, 'cover_unavailable') from None
            result = self.server.tickets.put(*export_book(project, fmt, language=data.get('language'), volume=data.get('volume'),
                                                          approved_only=data.get('approved_only', False),cover=art))
            return {**result, 'cover_included': art is not None}

        try:
            if action == 'backup_project':
                return self.server.tickets.put(*backup_book(data.get('project_id')))
            return restore_copy(data)
        except OverflowError:
            raise ShellError(413, 'backup_limit') from None

    def _dispatch(self, action, data):
        if action in ('shell_here', 'shell_left'):
            return self.server.view(data.get('id'), action == 'shell_here', data.get('seq'))
        if action == 'shell_status':
            with self.server.guard:
                key = data.get('id')
                n = len(self.server.views) - int(isinstance(key, str) and key in self.server.views)
                busy = bool(self.server.work_in_flight or self.server.busy())
            return {'version': VERSION, 'release_channel': RELEASE_CHANNEL, 'data_location': str(home()), 'diagnostics': diagnostic_report(),
                    'workspace_mode': workspace_mode(), 'other_windows': n, 'busy': busy, 'phase': 'ready',
                    'capabilities': {'project_backup': True, 'open_data_folder': os.name == 'nt', 'exit': True}}
        if action == 'shell_open_data':
            try:
                if os.name == 'nt':
                    os.startfile(str(home()))
                else:
                    raise OSError()
            except OSError:
                raise ShellError(422, 'opening_folder') from None
            return {'ok': True}
        if action == 'shell_exit':
            return self.server.request_exit(data.get('id'))
        return self.server.dispatch(action, data)

    def do_OPTIONS(self):
        self.fail(403, 'forbidden')


def reject_constant(value):
    raise ValueError('Non-finite JSON value.')


class ByteLease:
    def __init__(self, path):
        self.f = path.open('a+b', buffering=0)
        self.held = False
        self.f.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.held = True
        except OSError:
            self.f.close()

    def close(self):
        if self.held:
            self.f.close()
            self.held = False


class InstanceLock(ByteLease):
    def __init__(self, base):
        self.port = base / '.desktop-port'
        super().__init__(base / '.desktop.lock')
        if self.held:
            try:
                self.port.unlink(missing_ok=True)
            except OSError:
                super().close()
                raise

    def publish(self, port, identity=None):
        fd, tmp = tempfile.mkstemp(prefix='.instance-', dir=self.port.parent)
        try:
            with os.fdopen(fd, 'w', encoding='ascii') as handle:
                handle.write(json.dumps({'port': port, 'instance': identity}) if identity else str(port))
            os.replace(tmp, self.port)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp)

    def lookup(self):
        try:
            with self.port.open('rb') as data:
                obj = json.loads(data.read(512).decode('ascii'))
            if isinstance(obj, dict):
                port, identity = obj['port'], obj['instance']
                if not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', identity):
                    return None
            else:
                port, identity = obj, None
            if type(port) is int and 1 <= port <= 65535:
                with contextlib.closing(http.client.HTTPConnection('127.0.0.1', port, timeout=.35)) as c:
                    c.request('HEAD', '/shell-health' if identity else '/')
                    reply = c.getresponse()
                    valid = reply.getheader('X-Studio-Instance') == identity if identity else reply.getheader('Server', '').startswith('AI-Literary-Studio')
                    if reply.status == 200 and valid:
                        return f'http://127.0.0.1:{port}/'
        except (ValueError, KeyError, OSError, http.client.HTTPException):
            pass
        return None

    def existing(self, wait=2.5):
        end = time.monotonic() + wait
        while time.monotonic() < end:
            active = self.lookup()
            if active:
                return active
            time.sleep(.10)
        return None

    def close(self):
        if self.held:
            with contextlib.suppress(OSError):
                self.port.unlink()
            super().close()


def acquire_instance(base, wait=6):
    deadline = time.monotonic() + wait
    while True:
        lock = InstanceLock(base)
        if lock.held:
            return lock, None
        active = lock.lookup()
        if active:
            return None, active
        if time.monotonic() >= deadline:
            return None, None
        time.sleep(.10)


def program_lease():
    if os.name == 'nt' and (ROOT.parent / INSTALL_FLAG).is_file():
        return ByteLease(ROOT.parent.parent / '.studio-program.lock')
    return None


def is_local_workspace(path):
    if os.name == 'nt':
        import ctypes
        return not str(path).startswith('\\\\') and ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) != 4
    return True


def inside_installed_program_data(path):
    if not (ROOT.parent / INSTALL_FLAG).is_file():
        return False
    return path.resolve().is_relative_to(ROOT.parent.parent.resolve())


def config_workspace(workspace, portable):
    global WORKSPACE_MODE
    if portable:
        bundle = ROOT.parent
        if ROOT.name != 'app' or not (bundle / PORTABLE_FLAG).is_file() or (bundle / INSTALL_FLAG).exists():
            return 'startup-mode'
        if not is_local_workspace(bundle):
            return 'startup-location'
        os.environ['AI_LITERARY_STUDIO_HOME'] = str(bundle / 'Studio Library')
        WORKSPACE_MODE = 'portable'
    elif workspace is not None:
        path = Path(workspace).absolute()
        if not is_local_workspace(path) or inside_installed_program_data(path):
            return 'startup-location'
        os.environ['AI_LITERARY_STUDIO_HOME'] = str(path)
        WORKSPACE_MODE = 'custom'
    inherited = os.environ.get('AI_LITERARY_STUDIO_HOME') or os.environ.get('ALS_HOME')
    if inherited and inside_installed_program_data(Path(inherited)):
        return 'startup-location'
    return None


def browser_executables():
    found = []
    if os.name == 'nt':
        for var in ['ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA']:
            value = os.getenv(var)
            if not value:
                continue
            for sub in ['Microsoft/Edge/Application/msedge.exe', 'Google/Chrome/Application/chrome.exe']:
                exe = Path(value) / sub
                if exe.is_file() and exe not in found:
                    found.append(exe)
    return found


def app_window(url):
    for exe in browser_executables():
        try:
            proc = subprocess.Popen([str(exe), '--app=' + url, '--user-data-dir=' + str(home() / 'Browser'),
                                     '--no-first-run', '--no-default-browser-check',
                                     '--disable-background-networking', '--disable-component-update',
                                     '--disable-sync', '--disable-extensions'], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                if proc.wait(timeout=.7) != 0:
                    continue
            except subprocess.TimeoutExpired:
                pass
            return True
        except OSError:
            pass
    return False


def default_window(url):
    try:
        return webbrowser.open(url, new=1)
    except (webbrowser.Error, OSError):
        return False


def open_window(server, force_default=False):
    url = server.origin + '/'
    if not force_default and app_window(url):
        if server.first_window.wait(LAUNCH_CONFIRM_SECONDS):
            persist_diagnostic('ready', 'app-window')
            return
    if not server.closing and default_window(url):
        if server.first_window.wait(LAUNCH_CONFIRM_SECONDS):
            persist_diagnostic('ready', 'default-browser')
            return
    if not server.closing and not server.first_window.is_set():
        startup_error('startup-browser', details=url)


def notice(message):
    if os.name == 'nt' and not sys.stderr:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, 'AI Literary Studio', 64)
    elif sys.stderr:
        print(message, file=sys.stderr)


def startup_error(code, *, details=''):
    persist_diagnostic(code)
    notice('\n\n'.join(STARTUP[code]) + f'\n\n{VERSION} · {code}' + ('\n\n' + details if details else ''))


def preflight():
    if os.name == 'nt' and (sys.getwindowsversion().major < 10 or platform.machine().lower() not in ('amd64', 'x86_64')):
        return 'startup-platform'
    try:
        index = (ROOT / 'ui' / 'index.html').read_bytes()
        expected = set(re.findall(r'(?:src|href)=["\'](/[^"\']+)["\']', index.decode('utf-8')))
        if index.count(b'__STUDIO_SESSION__') != 1 or any(n not in FILES or not (ROOT / 'ui' / FILES[n]).is_file() for n in expected):
            return 'startup-assets'
        if not all((ROOT / p).is_file() for p in ('core/api.py', 'ui/faustitzdev.png', 'ui/cover.svg', 'exports/fonts/DejaVuSerif.ttf', 'exports/fonts/metrics.json')):
            return 'startup-assets'
    except (OSError, UnicodeError):
        return 'startup-assets'
    try:
        root = home()
        fd, file_path = tempfile.mkstemp(prefix='.startup-', dir=root)
        os.close(fd)
        os.unlink(file_path)
    except (PermissionError, OSError, ValueError):
        return 'startup-portable' if workspace_mode() == 'portable' else 'startup-data'
    return None


def main(args=None):
    parser = argparse.ArgumentParser(description='AI Literary Studio: local manuscript workshop')
    modes = parser.add_mutually_exclusive_group()
    for arg in ('--no-browser', '--browser', '--self-test', '--diagnose'):
        modes.add_argument(arg, action='store_true')
    parser.add_argument('--receipt', help=argparse.SUPPRESS)
    workspace = parser.add_mutually_exclusive_group()
    workspace.add_argument('--workspace', type=Path, help='Use this exact local data directory')
    workspace.add_argument('--portable-data', action='store_true', help='Use the library beside the complete portable bundle')
    a = parser.parse_args(args)
    if a.self_test:
        try:
            from scripts.smoke import run
            run()
            if a.receipt:
                Path(a.receipt).write_text('PASS\n', encoding='ascii')
        except Exception:
            if a.receipt:
                with contextlib.suppress(OSError):
                    Path(a.receipt).write_text('FAIL\n', encoding='ascii')
            if sys.stderr:
                print('FAIL: bundled smoke acceptance. No private data was read.', file=sys.stderr)
            return 1
        if sys.stdout:
            print('PASS: private loopback, project save/reopen, offline proposal, assigned EPUB/FB2/DOCX cover, 7 publication formats, and backup round trip')
        return 0
    code = config_workspace(a.workspace, a.portable_data) or preflight()
    if a.diagnose:
        if not code:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as local:
                    local.bind(('127.0.0.1', 0))
            except OSError:
                code = 'startup-loopback'
        report = diagnostic_report(code)
        if sys.stdout:
            print(json.dumps(report, ensure_ascii=True, indent=2))
        else:
            notice(json.dumps(report, ensure_ascii=True, indent=2))
        if code:
            if code not in ('startup-mode', 'startup-location'):
                persist_diagnostic(code)
        return int(code is not None)
    if code:
        if code in ('startup-mode', 'startup-location'):
            notice(' / '.join(STARTUP[code]))
        else:
            startup_error(code)
        return 1
    try:
        lock, active = acquire_instance(home())
    except OSError:
        startup_error('startup-data')
        return 1
    if lock is None:
        if active:
            if a.no_browser:
                if sys.stdout:
                    print(active, flush=True)
                return 0
            if (not a.browser and app_window(active)) or default_window(active):
                return 0
            startup_error('startup-browser', details=active)
        else:
            startup_error('startup-busy')
        return 1
    release = None
    try:
        try:
            release = program_lease()
        except OSError:
            startup_error('startup-updating')
            return 1
        if release is not None and not release.held:
            startup_error('startup-updating')
            return 1
        with StudioServer() as server:
            lock.publish(server.server_port, server.identity)
            if a.no_browser:
                persist_diagnostic('ready', 'headless')
                if sys.stdout:
                    print(server.origin + '/', flush=True)
            else:
                threading.Thread(target=open_window, args=(server, a.browser), daemon=True).start()
            threading.Thread(target=server.lifetime, args=(not a.no_browser,), daemon=True).start()
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    except OSError:
        startup_error('startup-loopback')
        return 1
    finally:
        if release is not None:
            release.close()
        lock.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
