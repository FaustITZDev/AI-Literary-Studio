import io,re,shutil,subprocess,tempfile,unittest,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from exports import FORMATS,export_book
def fixture():
    return {'id':'testing-book','title':'Чернила & Ink','language':'ru','author':'Мира Левина','idea':'PRIVATE_IDEA','canon':[{'secret':'PRIVATE_CANON'}],'provider_key':'PRIVATE_KEY','proposals':[{'text':'UNACCEPTED_DRAFT'}],'scenes':[{'title':'Перрон','volume':'1','chapter':'1','status':'final','text':'Она оставила ключ у окна.\n\n«Ёлки», — прошептал Илья.'},{'title':'Platform & rain','volume':'2','chapter':'1','status':'draft','text':'A lamp caught the rain.\nA second line.'},{'title':'Утро','volume':'1','chapter':'2','status':'review','text':'Поезд не пришёл.'}]}
class Publishing(unittest.TestCase):
    def test_formats_and_private_fields(self):
        for f in FORMATS:
            name,mime,blob=export_book(fixture(),f);self.assertTrue(blob and mime);self.assertTrue(name.startswith('Чернила & Ink.'));allbytes=blob
            if zipfile.is_zipfile(io.BytesIO(blob)):
                with zipfile.ZipFile(io.BytesIO(blob)) as z:self.assertIsNone(z.testzip());allbytes=b''.join(z.read(n) for n in z.namelist())
            for tag in (b'PRIVATE_',b'UNACCEPTED_DRAFT'):self.assertNotIn(tag,allbytes)
    def test_scopes_and_hierarchy(self):
        p=fixture();s=export_book(p,'md')[2].decode();self.assertEqual(s.count('## Том 1'),1);self.assertLess(s.find('### Глава 2'),s.find('## Том 2'))
        self.assertNotIn('Поезд',export_book(p,'txt',approved_only=True)[2].decode());self.assertNotIn('Перрон',export_book(p,'txt',volume='2')[2].decode());self.assertIn('Chapter 1',export_book(p,'txt',language='en')[2].decode())
        with self.assertRaises(ValueError):export_book(p,'txt',volume='10')
        with self.assertRaises(ValueError):export_book(p,'private-json')
        with self.assertRaises(ValueError):export_book(p,'txt',approved_only='yes')
    def test_docx_package_and_bookmarks(self):
        with zipfile.ZipFile(io.BytesIO(export_book(fixture(),'docx')[2])) as z:
            for n in z.namelist():ET.fromstring(z.read(n))
            root=ET.fromstring(z.read('word/document.xml'));ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};self.assertEqual(len(root.findall('.//w:bookmarkStart',ns)),3);self.assertEqual(len(root.findall('.//w:hyperlink',ns)),3);self.assertIn('Она оставила ключ',''.join(root.itertext()));self.assertIn('PAGE',z.read('word/footer1.xml').decode())
    def test_epub_manifest_spine_and_navigation(self):
        with zipfile.ZipFile(io.BytesIO(export_book(fixture(),'epub')[2])) as z:
            self.assertEqual(z.infolist()[0].filename,'mimetype');self.assertEqual(z.infolist()[0].compress_type,zipfile.ZIP_STORED);self.assertEqual(z.read('mimetype'),b'application/epub+zip')
            for n in z.namelist():
                if n.endswith(('.xml','.xhtml','.opf')):ET.fromstring(z.read(n))
            root=ET.fromstring(z.read('EPUB/book.opf'));ns={'o':'http://www.idpf.org/2007/opf'};ids={t.attrib['id']:t.attrib['href'] for t in root.findall('.//o:item',ns)}
            for item in root.findall('.//o:itemref',ns):self.assertIn('EPUB/'+ids[item.attrib['idref']],z.namelist())
            links=ET.fromstring(z.read('EPUB/nav.xhtml')).findall('.//{http://www.w3.org/1999/xhtml}a');self.assertEqual(len(links),3)
            for x in links:self.assertIn('EPUB/'+x.attrib['href'],z.namelist())
    def test_fb2_sections(self):
        root=ET.fromstring(export_book(fixture(),'fb2')[2]);n={'f':'http://www.gribuser.ru/xml/fictionbook/2.0'};self.assertEqual(len(root.findall('f:body/f:section',n)),2);self.assertEqual(len(root.findall('f:body/f:section/f:section',n)),3);self.assertEqual(root.findtext('f:description/f:title-info/f:author/f:nickname',namespaces=n),'Мира Левина');self.assertIn('Ёлки',' '.join(root.itertext()))
    def test_filename_and_bundle(self):
        p=fixture();p['title']='CON';self.assertEqual(export_book(p,'txt')[0],'Book-CON.txt')
        with zipfile.ZipFile(io.BytesIO(export_book(p,'bundle')[2])) as z:self.assertIn('volumes/002/chapters/001.txt',z.namelist());self.assertEqual(len(z.namelist()),5)
    def test_pdf_structure(self):
        b=export_book(fixture(),'pdf')[2];self.assertTrue(b.startswith(b'%PDF-1.7'));self.assertIn(b'/FontFile2',b);self.assertIn(b'/ToUnicode',b);self.assertEqual(b.count(b'/Subtype /Link'),3);self.assertEqual(len(re.findall(rb'/Type /Page\b',b)),5)
    @unittest.skipUnless(shutil.which('pdftotext') and shutil.which('pdffonts'),'Poppler is an optional independent PDF validator')
    def test_poppler_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'proof.pdf';p.write_bytes(export_book(fixture(),'pdf')[2]);txt=subprocess.check_output(['pdftotext','-enc','UTF-8',str(p),'-']).decode()
            for s in ('Чернила & Ink','Мира Левина','Оглавление','Она оставила ключ у окна.','«Ёлки», — прошептал Илья.','A lamp caught the rain.'):self.assertIn(s,txt)
            self.assertNotIn('PRIVATE_',txt);self.assertNotIn('UNACCEPTED_DRAFT',txt);self.assertRegex(subprocess.check_output(['pdffonts',str(p)],text=True),r'DejaVuSerif.*yes\s+no\s+yes')
    def test_long_manuscript(self):
        p=fixture();p['scenes'][0]['text']=('Окно и сад. '*2900)+'\n\nКОНЕЦ';b=export_book(p,'pdf',volume='1')[2];self.assertGreater(len(re.findall(rb'/Type /Page\b',b)),10)
    def test_named_volume_does_not_merge_with_rendered_numeric_label(self):
        p=fixture();p['scenes'][1]['volume']='Том 1';p['scenes'][1]['chapter']='CIVIL';p['scenes'][1]['text']='Отдельный том.'
        self.assertNotIn('Отдельный том.',export_book(p,'txt',volume='1')[2].decode());self.assertNotIn('Илья',export_book(p,'txt',volume='Том 1')[2].decode())
        with zipfile.ZipFile(io.BytesIO(export_book(p,'bundle')[2])) as z:self.assertIn('volumes/002/chapters/001.txt',z.namelist())
        self.assertIn('CIVIL',export_book(p,'txt',volume='Том 1')[2].decode());self.assertNotIn('Глава CIVIL',export_book(p,'txt',volume='Том 1')[2].decode())
    def test_literal_named_all_and_empty_final_filter(self):
        p=fixture();p['scenes'][1]['volume']='all';self.assertIn('A lamp',export_book(p,'txt',volume='all')[2].decode());self.assertNotIn('Илья',export_book(p,'txt',volume='all')[2].decode())
        with self.assertRaisesRegex(ValueError,'No scenes match'):export_book(p,'txt',volume='all',approved_only=True)
    def test_pdf_never_silently_substitutes_an_unsupported_character(self):
        p=fixture();p['scenes'][0]['text']='Подлёдная станция. 𰻞'
        self.assertIn('𰻞',export_book(p,'txt')[2].decode())
        from exports.pdf import UnsupportedGlyphs
        with self.assertRaises(UnsupportedGlyphs):export_book(p,'pdf')
        p['scenes'][0]['text']='Ёлки и соловьй.'; self.assertTrue(export_book(p,'pdf')[2].startswith(b'%PDF'))
    def test_export_rejects_malformed_metadata_and_bounds_text(self):
        from unittest.mock import patch
        with self.assertRaises(ValueError):export_book(fixture(),'txt',language=['ru'])
        with self.assertRaises(ValueError):export_book(fixture(),'txt',volume=['1'])
        with patch('exports.model.MAX_CHARACTERS',10):
            with self.assertRaises(OverflowError):export_book(fixture(),'txt')
        p=fixture();p['title']='COM¹ .draft';self.assertTrue(export_book(p,'txt')[0].startswith('Book-'))
if __name__=='__main__':unittest.main()
