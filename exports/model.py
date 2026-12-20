from dataclasses import dataclass
import re
import uuid

MAX_CHARACTERS = 24_000_000
MAX_UTF8_BYTES = 40 * 1024**2
MAX_SCENES = 10_000
DISALLOWED_XML = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')
ROMAN = re.compile(r'(?=[MDCLXVI]+\Z)M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})\Z')


@dataclass
class Scene:
    title: str
    text: str


@dataclass
class Chapter:
    volume: str
    title: str
    scenes: list
    number: int
    volume_key: str


@dataclass(frozen=True)
class Cover:
    data: bytes
    mime: str
    extension: str
    width: int
    height: int

    @property
    def filename(self):
        return 'cover.' + self.extension


def publication_cover(asset):
    if asset is None:
        return None
    if not isinstance(asset, dict):
        raise ValueError('Invalid cover asset.')
    data, mime, ext, width, height = (asset.get(k) for k in ('data','mime','extension','width','height'))
    allowed = {'png': ('image/png', b'\x89PNG\r\n\x1a\n'), 'jpg': ('image/jpeg', b'\xff\xd8')}
    mode = allowed.get(ext) if isinstance(ext, str) else None
    if (mode is None or mime != mode[0] or not isinstance(data, bytes) or len(data)>5*1024**2
            or not data.startswith(mode[1]) or type(width) is not int or type(height) is not int
            or not 1<=width<=6000 or not 1<=height<=6000 or width*height>16_000_000):
        raise ValueError('Invalid verified cover asset.')
    return Cover(data, mime, ext, width, height)


@dataclass
class Book:
    title: str
    author: str
    lang: str
    uid: str
    chapters: list
    cover: Cover | None = None

    def t(self, en, ru):
        return ru if self.lang == 'ru' else en


def clean(value):
    if value is None:
        return ''
    if not isinstance(value, str):
        raise ValueError('Invalid manuscript text.')
    return DISALLOWED_XML.sub('', value.replace('\r\n', '\n').replace('\r', '\n'))


def label(value):
    if type(value) is int:
        value = str(value)
    if value is None or value == '':
        return '1'
    if not isinstance(value, str) or len(value) > 200 or not value.strip():
        raise ValueError('Invalid volume or chapter label.')
    return value


def heading(kind, value, lang):
    s = ' '.join(clean(value).split()) or '1'
    if s.isdecimal() or ((s.isupper() or s.islower()) and ROMAN.fullmatch(s.upper())):
        labels = {'ru': {'volume': 'Том', 'chapter': 'Глава'}, 'en': {'volume': 'Volume', 'chapter': 'Chapter'}}
        return labels[lang][kind] + ' ' + s
    return s


def book_from(project, language=None, volume=None, approved_only=False, cover=None):
    if not isinstance(project, dict) or type(approved_only) is not bool:
        raise ValueError('Invalid export filters.')
    lang = project.get('language', 'ru') if language is None else language
    if not isinstance(lang, str) or lang.lower().split('-')[0] not in ('ru', 'en'):
        raise ValueError('Invalid language.')
    lang = lang.lower().split('-')[0]
    title = ' '.join(clean(project.get('title')).split()) or ('Без названия' if lang == 'ru' else 'Untitled')
    author = ' '.join(clean(project.get('author')).split())
    wanted = None if volume in (None, '') else label(volume)
    scenes = project.get('scenes')
    if not isinstance(scenes, list):
        raise ValueError('Invalid manuscript scenes.')
    if len(scenes) > MAX_SCENES:
        raise OverflowError('export too large')
    groups = {}
    count = encoded = 0
    for s in scenes:
        if not isinstance(s, dict):
            raise ValueError('Invalid manuscript scene.')
        vk = label(s.get('volume'))
        if wanted is not None and wanted != vk:
            continue
        if approved_only and s.get('status') not in ('final', 'approved'):
            continue
        ck = label(s.get('chapter'))
        text = s.get('text')
        if text is not None and not isinstance(text, str):
            raise ValueError('Invalid manuscript text.')
        count += len(text or '')
        if count > MAX_CHARACTERS:
            raise OverflowError('export too large')
        body = clean(text).strip()
        if approved_only and not body:
            continue
        encoded += len(body.encode('utf-8'))
        if encoded > MAX_UTF8_BYTES:
            raise OverflowError('export too large')
        c = groups.setdefault(vk, {}).get(ck)
        if c is None:
            c = Chapter(heading('volume', vk, lang), heading('chapter', ck, lang), [], 0, vk)
            groups[vk][ck] = c
        c.scenes.append(Scene(' '.join(clean(s.get('title')).split()) or ('Сцена' if lang == 'ru' else 'Scene'), body))
    chapters = [c for group in groups.values() for c in group.values()]
    if not chapters:
        raise ValueError('No scenes match the export filters.')
    for i, c in enumerate(chapters, 1):
        c.number = i
    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, 'ai-literary-studio:' + str(project.get('id', title)) + ':' + ('full' if wanted is None else 'volume:' + wanted)))
    return Book(title, author, lang, uid, chapters, publication_cover(cover))


def paragraphs(s):
    return [p for p in re.split(r'\n[\t ]*\n+', s.strip()) if p.strip()]


def filename(value, fallback='Manuscript'):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', '_', clean(value)).strip(' .')[:80].rstrip(' .') or fallback
    stem = s.split('.')[0].rstrip(' ').upper()
    if stem in {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$', *(f'COM{i}' for i in '123456789¹²³'), *(f'LPT{i}' for i in '123456789¹²³')}:
        s = 'Book-' + s
    return s
