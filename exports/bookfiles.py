from datetime import datetime,timezone
from io import BytesIO
from xml.sax.saxutils import escape as E, quoteattr as Q
import base64,re,zipfile
from .model import paragraphs
XML='<?xml version="1.0" encoding="UTF-8"?>\n'
OD='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
PKG='http://schemas.openxmlformats.org/package/2006/relationships'
XLINK='http://www.w3.org/1999/xlink'
WP='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
DRAW='http://schemas.openxmlformats.org/drawingml/2006/main'
PIC='http://schemas.openxmlformats.org/drawingml/2006/picture'
def zfiles(items,stored=None):
    f=BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        for name,val in items:
            info=zipfile.ZipInfo(name,(2000,1,1,0,0,0));info.create_system=0;z.writestr(info,val.encode('utf-8') if isinstance(val,str) else val,compress_type=zipfile.ZIP_STORED if name==stored or name.endswith(('.png','.jpg')) else zipfile.ZIP_DEFLATED)
    return f.getvalue()
def textfile(b,md):
    h=lambda level,s:('#'*level+' '+re.sub(r'([\\*_#\[\]<>])',r'\\\1',s)) if md else s
    out=[h(1,b.title)]+([b.author] if b.author else []);v=None
    for c in b.chapters:
        if c.volume_key!=v:v=c.volume_key;out.append(h(2,c.volume))
        out.append(h(3,c.title))
        for s in c.scenes:out.extend([h(4,s.title),s.text])
    return ('\n\n'.join(out).rstrip()+'\n').encode('utf-8')
def bundle(b):
    files=[('manuscript.md',textfile(b,True)),('manuscript.txt',textfile(b,False))];v=None;i=j=0
    for c in b.chapters:
        if v!=c.volume_key:v=c.volume_key;i+=1;j=0
        j+=1;files.append((f'volumes/{i:03}/chapters/{j:03}.txt',c.volume+'\n\n'+c.title+'\n\n'+'\n\n'.join(s.title+'\n\n'+s.text for s in c.scenes)+'\n'))
    return zfiles(files)
def epub(b):
    toc=b.t('Contents','Оглавление');name=E(b.title);author=E(b.author);refs=[];man=[];nav=[];parts=[];v=None
    def doc(t,s):return XML+'<!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="'+b.lang+'" lang="'+b.lang+'"><head><title>'+E(t)+'</title><link rel="stylesheet" type="text/css" href="book.css"/></head><body>'+s+'</body></html>'
    front='';landmarks=''
    if b.cover:
        art=b.cover; label=b.t('Cover', 'Обложка'); media=art.filename
        man += [f'<item id="cover-image" href="{media}" media-type="{art.mime}" properties="cover-image"/>','<item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>']
        front='<itemref idref="cover-page"/>'
        landmarks=f'<nav epub:type="landmarks" hidden="hidden"><h2>{label}</h2><ol><li><a epub:type="cover" href="cover.xhtml">{label}</a></li></ol></nav>'
        parts += [('EPUB/'+media,art.data),('EPUB/cover.xhtml',doc(label,'<section epub:type="cover" class="cover"><img src="'+media+'" alt='+Q(label+' — '+b.title)+' width="'+str(art.width)+'" height="'+str(art.height)+'"/></section>'))]
    parts.append(('EPUB/title.xhtml',doc(b.title,'<section epub:type="titlepage"><h1>'+name+'</h1>'+('<p>'+author+'</p>' if author else '')+'</section>')))

    for c in b.chapters:
        dest=f'chapter-{c.number}.xhtml'
        if v!=c.volume_key:
            if v is not None:nav.append('</ol></li>')
            v=c.volume_key;nav.append('<li><span>'+E(c.volume)+'</span><ol>')
        nav.append(f'<li><a href="{dest}">{E(c.title)}</a></li>');man.append(f'<item id="c{c.number}" href="{dest}" media-type="application/xhtml+xml"/>');refs.append(f'<itemref idref="c{c.number}"/>')
        body=['<section epub:type="chapter"><p class="volume">'+E(c.volume)+'</p><h1>'+E(c.title)+'</h1>']
        for s in c.scenes:body.extend(['<section><h2>'+E(s.title)+'</h2>',*['<p>'+E(p).replace('\n','<br/>')+'</p>' for p in paragraphs(s.text)],'</section>'])
        parts.append(('EPUB/'+dest,doc(c.title,''.join(body)+'</section>')))
    if v is not None:nav.append('</ol></li>')
    opf=XML+'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="bookid">urn:uuid:'+b.uid+'</dc:identifier><dc:title>'+name+'</dc:title><dc:language>'+b.lang+'</dc:language>'+('<dc:creator>'+author+'</dc:creator>' if author else '')+'<meta property="dcterms:modified">'+datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')+'</meta></metadata><manifest><item id="title" href="title.xhtml" media-type="application/xhtml+xml"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="css" href="book.css" media-type="text/css"/> '+''.join(man)+'</manifest><spine>'+front+'<itemref idref="title"/><itemref idref="nav"/>'+''.join(refs)+'</spine></package>'
    return zfiles([('mimetype','application/epub+zip'),('META-INF/container.xml',XML+'<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="EPUB/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'),('EPUB/book.opf',opf),('EPUB/nav.xhtml',doc(toc,'<nav epub:type="toc" id="toc"><h1>'+toc+'</h1><ol>'+''.join(nav)+'</ol></nav>'+landmarks)),('EPUB/book.css','body{font-family:serif;line-height:1.55;margin:5%}h1,h2,.volume{page-break-after:avoid} h1{font-size:1.8em}h2{font-size:1.2em;margin-top:1.6em}.volume{font-style:italic}p{margin:.5em 0;widows:2;orphans:2}.cover{text-align:center}.cover img{display:block;width:auto;height:auto;max-width:100%;margin:auto}')]+parts,'mimetype')
def fb2(b):
    a=E(b.author) or b.t('Anonymous','Без подписи');t=E(b.title);v=None;out=[]
    for c in b.chapters:
        if v!=c.volume_key:
            if v is not None:out.append('</section>')
            v=c.volume_key;out.append('<section><title><p>'+E(c.volume)+'</p></title>')
        out.append(f'<section id="c{c.number}"><title><p>'+E(c.title)+'</p></title>')
        for s in c.scenes:
            ps=''.join('<p>'+E(line)+'</p>' for p in paragraphs(s.text) for line in p.split('\n') if line.strip()) or '<empty-line/>'
            out.append('<section><title><p>'+E(s.title)+'</p></title>'+ps+'</section>')
        out.append('</section>')
    if v is not None:out.append('</section>')
    d=datetime.now(timezone.utc).date().isoformat()
    art=b.cover
    coverpage='<coverpage><image l:href="#studio-cover"/></coverpage>' if art else ''
    binary=(f'<binary id="studio-cover" content-type="{art.mime}">'+base64.b64encode(art.data).decode('ascii')+'</binary>') if art else ''
    return (XML+'<FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="'+XLINK+'"><description><title-info><genre>unrecognised</genre><author><nickname>'+a+'</nickname></author><book-title>'+t+'</book-title>'+coverpage+'<lang>'+b.lang+'</lang></title-info><document-info><author><nickname>AI Literary Studio</nickname></author><program-used>AI Literary Studio</program-used><date value="'+d+'">'+d+'</date><id>'+b.uid+'</id><version>1.0</version></document-info></description><body><title><p>'+t+'</p></title>'+''.join(out)+'</body>'+binary+'</FictionBook>').encode()
def _word_cover(book):
    art = book.cover
    scale = min(5_725_000 / art.width, 7_550_000 / art.height)
    width, height = round(scale * art.width), round(scale * art.height)
    alt = Q(book.t('Cover: ', 'Обложка: ') + book.title)
    return f'''<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{width}" cy="{height}"/><wp:docPr id="1" name="Book cover" descr={alt}/><wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr><a:graphic><a:graphicData uri="{PIC}"><pic:pic><pic:nvPicPr><pic:cNvPr id="1" name="Cover"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="cover-image"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width}" cy="{height}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'''

def docx(b):
    def p(s,style='Normal',break_before=False,mark=None,link=None):
        content='<w:r>'+''.join(('<w:br/>' if i else '')+'<w:tab/>'.join('<w:t xml:space="preserve">'+E(run)+'</w:t>' for run in line.split('\t')) for i,line in enumerate(s.split('\n')))+'</w:r>'
        if mark:content=f'<w:bookmarkStart w:id="{mark}" w:name="chapter{mark}"/>'+content+f'<w:bookmarkEnd w:id="{mark}"/>'
        if link:content=f'<w:hyperlink w:anchor="chapter{link}">'+content+'</w:hyperlink>'
        return '<w:p><w:pPr><w:pStyle w:val="'+style+'"/>'+('<w:pageBreakBefore/>' if break_before else '')+'</w:pPr>'+content+'</w:p>'
    art=b.cover
    cover=[_word_cover(b)] if art else []
    out=cover+[p(b.title,'Title',break_before=bool(art))]+([p(b.author,'Byline')] if b.author else [])+[p(b.t('Contents','Оглавление'),'TocTitle',True)];v=None
    for c in b.chapters:
        if v!=c.volume_key:v=c.volume_key;out.append(p(c.volume,'Volume'))
        out.append(p(c.title,'Entry',link=c.number))
    for c in b.chapters:
        out.extend([p(c.volume,'Volume',True),p(c.title,'Heading1',mark=c.number)])
        for s in c.scenes:out.append(p(s.title,'Heading2'));out.extend(p(t) for t in paragraphs(s.text))
    out.append('<w:sectPr><w:footerReference w:type="default" r:id="f1"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>')
    styles=[]
    for sid,label,sz,before,after in [('Normal','Normal',24,0,125),('Title','Title',56,480,220),('Byline','Byline',28,120,240),('Volume','Volume',22,220,100),('Heading1','heading 1',42,0,220),('Heading2','heading 2',30,290,100),('TocTitle','Contents title',40,100,300),('Entry','Contents entry',24,20,50)]:
        head=sid in ('Title','Heading1','Heading2','TocTitle');st='<w:style w:type="paragraph" w:styleId="'+sid+'"'+(' w:default="1"' if sid=='Normal' else '')+'><w:name w:val="'+label+'"/>'+('<w:basedOn w:val="Normal"/>' if sid!='Normal' else '')+'<w:pPr>'+('<w:keepNext/>' if head or sid=='Volume' else '')+'<w:widowControl/>'+f'<w:spacing w:before="{before}" w:after="{after}" w:line="300" w:lineRule="auto"/>'+('<w:ind w:left="300"/>' if sid=='Entry' else '')+(f'<w:outlineLvl w:val="{int(sid[-1])-1}"/>' if sid.startswith('Heading') else '')+'</w:pPr><w:rPr><w:rFonts w:ascii="Georgia" w:hAnsi="Georgia"/>'+('<w:b/>' if head else '')+('<w:i/>' if sid in ('Volume','Byline') else '')+f'<w:sz w:val="{sz}"/><w:lang w:val="'+('ru-RU' if b.lang=='ru' else 'en-US')+'"/></w:rPr></w:style>';styles.append(st)
    img_type=f'<Default Extension="{art.extension}" ContentType="{art.mime}"/>' if art else ''
    img_rel=f'<Relationship Id="cover-image" Type="{OD}/image" Target="media/{art.filename}"/>' if art else ''
    types=XML+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+img_type+''.join(f'<Override PartName="/word/{x}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.{y}+xml"/>' for x,y in [('document','document.main'),('styles','styles'),('footer1','footer')])+'</Types>'
    rels=XML+f'<Relationships xmlns="{PKG}"><Relationship Id="d1" Type="{OD}/officeDocument" Target="word/document.xml"/></Relationships>'
    dr=XML+f'<Relationships xmlns="{PKG}"><Relationship Id="s1" Type="{OD}/styles" Target="styles.xml"/><Relationship Id="f1" Type="{OD}/footer" Target="footer1.xml"/>{img_rel}</Relationships>'
    footer=XML+f'<w:ftr xmlns:w="{W}"><w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:fldSimple w:instr="PAGE"><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>'
    files=[('[Content_Types].xml',types),('_rels/.rels',rels),('word/_rels/document.xml.rels',dr),('word/styles.xml',XML+f'<w:styles xmlns:w="{W}">'+''.join(styles)+'</w:styles>'),('word/footer1.xml',footer),('word/document.xml',XML+f'<w:document xmlns:w="{W}" xmlns:r="{OD}" xmlns:wp="{WP}" xmlns:a="{DRAW}" xmlns:pic="{PIC}"><w:body>'+''.join(out)+'</w:body></w:document>')]
    if art:files.append(('word/media/'+art.filename,art.data))
    return zfiles(files)
