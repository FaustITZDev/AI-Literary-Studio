import base64
import io
import os
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from core import api, covers, storage as st
from exports import export_book
from exports.recovery import BackupInvalid, backup_book, restore_copy
from test_exports import fixture


def raster(rgb=(35,65,112)):
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    width,height=30,45
    rows=(b'\0'+bytes(rgb)*width)*height
    return covers.PNG_MAGIC+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')


def asset(rgb=(35,65,112)):
    data,meta=covers.inspect(raster(rgb))
    return {**meta,'data':data,'filename':'PRIVATE_LOCAL_FILENAME.png','kind':'custom'}


class CoverPublishing(unittest.TestCase):
    def test_epub_cover_metadata_matches_actual_inert_bytes(self):
        cover=asset(); _,_,blob=export_book(fixture(),'epub',cover=cover)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertEqual(z.read('EPUB/cover.png'),cover['data'])
            package=ET.fromstring(z.read('EPUB/book.opf'))
            ns={'o':'http://www.idpf.org/2007/opf'}
            img=[e for e in package.findall('o:manifest/o:item',ns) if e.attrib.get('properties')=='cover-image']
            self.assertEqual([(i.attrib['href'],i.attrib['media-type']) for i in img],[('cover.png','image/png')])
            self.assertEqual(package.find('o:spine/o:itemref',ns).attrib['idref'],'cover-page')
            all_data=b''.join(z.read(n) for n in z.namelist()); self.assertNotIn(b'PRIVATE_LOCAL_FILENAME',all_data)

    def test_docx_and_fb2_link_the_local_image(self):
        cover=asset(); p=fixture();
        _,_,blob=export_book(p,'docx',cover=cover)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            self.assertEqual(z.read('word/media/cover.png'),cover['data'])
            t=ET.fromstring(z.read('word/document.xml'))
            embeds=[tag.attrib.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed') for tag in t.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}blip')]
            self.assertEqual(embeds,['cover-image']); self.assertIn(b'Target="media/cover.png"',z.read('word/_rels/document.xml.rels'))
        _,_,blob=export_book(p,'fb2',cover=cover)
        book=ET.fromstring(blob); ns={'f':'http://www.gribuser.ru/xml/fictionbook/2.0'}
        image=book.find('f:description/f:title-info/f:coverpage/f:image',ns); binary=book.find('f:binary',ns)
        self.assertEqual(image.get('{http://www.w3.org/1999/xlink}href'),'#'+binary.get('id'))
        self.assertEqual(base64.b64decode(binary.text),cover['data'])
        self.assertNotIn(b'PRIVATE_LOCAL_FILENAME',blob)

    def test_jpeg_media_type_and_extension_are_consistent(self):
        data=base64.b64decode('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAWABADASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/8QAFgEBAQEAAAAAAAAAAAAAAAAAAAQG/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwDAQACEQMRAD8AmQETLAAP/9k=')
        data,meta=covers.inspect(data,'image/jpeg'); art={**meta,'data':data}
        p=fixture()
        for fmt, member, markup in [('epub','EPUB/cover.jpg','EPUB/book.opf'),('docx','word/media/cover.jpg','[Content_Types].xml')]:
            with self.subTest(format=fmt), zipfile.ZipFile(io.BytesIO(export_book(p,fmt,cover=art)[2])) as z:
                self.assertEqual(z.read(member),data); self.assertIn(b'image/jpeg',z.read(markup))
        xml=ET.fromstring(export_book(p,'fb2',cover=art)[2]);found=xml.find('{http://www.gribuser.ru/xml/fictionbook/2.0}binary')
        self.assertEqual(found.attrib['content-type'],'image/jpeg'); self.assertEqual(base64.b64decode(found.text),data)

    def test_text_formats_and_pdf_do_not_embed_binary_artwork(self):
        cover=asset(); p=fixture()
        for fmt in ('txt','md','bundle','pdf'):
            with self.subTest(format=fmt):
                b=export_book(p,fmt,cover=cover)[2]
                self.assertNotIn(cover['data'],b)
                if zipfile.is_zipfile(io.BytesIO(b)):
                    with zipfile.ZipFile(io.BytesIO(b)) as archive:
                        self.assertFalse(any('cover' in name for name in archive.namelist()))


class BackupCoverHistory(unittest.TestCase):
    def setUp(self):
        workspace=tempfile.TemporaryDirectory(prefix='studio-обложка-')
        self.addCleanup(workspace.cleanup)
        env=patch.dict(os.environ,{'AI_LITERARY_STUDIO_HOME':workspace.name}); env.start(); self.addCleanup(env.stop)
        self.pid=api.handle('create_project',{'title':'Синий каталог','idea':'Учебная обложка','language':'ru'})['project']['id']

    def assign(self, color):
        return api.handle('save_cover',{'project_id':self.pid,'filename':'Моя Обложка.png','mime':'image/png','content_b64':base64.b64encode(raster(color)).decode('ascii')})['cover']

    def test_restored_copy_keeps_current_and_snapshot_cover(self):
        early=self.assign((34,65,112)); snap=api.handle('snapshot_project',{'project_id':self.pid,'label':'Старая обложка'})['snapshot']['id']; late=self.assign((125,24,51))
        _,_,blob=backup_book(self.pid)
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for m in (early,late):self.assertIn(f"book/cover/{m['sha256']}.png",z.namelist())
        copied=restore_copy(blob)['project'];self.assertNotEqual(copied['id'],self.pid)
        self.assertEqual(api.handle('get_cover',{'project_id':copied['id']})['cover']['sha256'],late['sha256'])
        historical=st.read_snapshot(copied['id'],snap)['project'];self.assertEqual(historical['cover']['sha256'],early['sha256'])
        self.assertEqual(covers.active_asset(historical)['data'],raster((34,65,112)))

    def test_missing_current_artwork_is_not_packed_as_good_backup(self):
        m=self.assign((125,24,51)); path=st.project_dir(self.pid)/'cover'/(m['sha256']+'.png');path.unlink()
        with self.assertRaises(BackupInvalid):backup_book(self.pid)
        self.assertEqual(len(st.list_projects()),1)


if __name__=='__main__':unittest.main()
