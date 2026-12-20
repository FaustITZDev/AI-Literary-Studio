from dataclasses import dataclass,field
from functools import lru_cache
from pathlib import Path
import json,unicodedata,zlib
from .model import paragraphs
LEFT,RIGHT,BOTTOM=48,372,59

class UnsupportedGlyphs(ValueError):
    pass

@lru_cache(1)
def fontdata():
    p=Path(__file__).resolve().parent/'fonts';m=json.loads((p/'metrics.json').read_text('utf-8'))
    return m,{chr(int(k)):v for k,v in m['glyphs'].items()},(p/'DejaVuSerif.ttf').read_bytes()
def u(s):return b'<FEFF'+s.encode('utf-16-be').hex().upper().encode()+b'>'
class Font:
    def __init__(self):self.m,self.g,self.ttf=fontdata();self.cids={};self.fallback=self.g.get('\ufffd',self.g['?'])
    def width(self,s,sz):return sum(self.g.get(c,self.fallback)[1] for c in s)*sz/1000
    def ids(self,s):
        out=bytearray()
        for c in s:
            if c not in self.cids:
                if len(self.cids)>=65534:raise OverflowError()
                self.cids[c]=len(self.cids)+1
            out.extend(self.cids[c].to_bytes(2,'big'))
        return out.hex().upper()
    def wrap(self,s,sz,width):
        for hardline in s.split('\n'):
            line='';used=0;sp=self.width(' ',sz)
            for w in hardline.split():
                ww=self.width(w,sz)
                if line and used+sp+ww>width:yield line;line='';used=0
                if ww>width:
                    for c in w:
                        step=self.width(c,sz)
                        if line and used+step>width:yield line;line='';used=0
                        line+=c;used+=step
                else:
                    if line:line+=' ';used+=sp
                    line+=w;used+=ww
            yield line
@dataclass
class Page:
    header:str=''
    y:float=520
    lines:list=field(default_factory=list)
    links:list=field(default_factory=list)
    rules:list=field(default_factory=list)
    def put(self,x,y,size,txt,tone=0):self.lines.append((x,y,size,txt,tone))
class Layout:
    def __init__(self,f):self.f=f;self.pages=[];self.header=''
    def new(self,header=None):
        if header is not None:self.header=header
        p=Page(self.header);self.pages.append(p);return p
    @property
    def p(self):return self.pages[-1]
    def room(self,h):
        if self.p.y-h<BOTTOM and self.p.lines:self.new()
    def gap(self,n):self.p.y-=n
    def text(self,txt,sz=11.2,lead=16,x=LEFT,right=RIGHT,tone=0,keep=0):
        lines=list(self.f.wrap(txt,sz,right-x));self.room(min(2,len(lines))*lead+keep)
        for line in lines:self.room(lead);self.p.put(x,self.p.y,sz,line,tone);self.p.y-=lead
def layout(b,f):
    body=Layout(f);starts={}
    for c in b.chapters:
        body.new(c.volume+'  /  '+c.title);starts[c.number]=len(body.pages)-1
        body.text(c.volume,10,16,tone=1);body.gap(4);body.text(c.title,22,28,keep=16);body.gap(7)
        for s in c.scenes:
            body.text(s.title,14,19,keep=30);body.gap(4)
            for p in paragraphs(s.text):body.text(p);body.gap(6)
            body.gap(8)
    front=Layout(f);cover=front.new();cover.y=395;cover.rules.append((LEFT,438,LEFT+48,438));front.text(b.title,29,39);front.gap(14)
    if b.author:front.text(b.author,15,22,tone=1)
    front.new();front.text(b.t('Contents','Оглавление'),25,32);front.gap(17);v=None
    for c in b.chapters:
        lines=list(f.wrap(c.title,11.4,RIGHT-LEFT-46));height=len(lines)*16+5
        if c.volume_key!=v:front.room(min(height,42)+24);front.text(c.volume,12.5,19,keep=20);v=c.volume_key
        front.room(min(height,38));start=front.p;y=start.y
        for line in lines:front.room(16);front.p.put(LEFT+8,front.p.y,11.4,line);front.p.y-=16
        start.links.append((LEFT+4,y-4,RIGHT,y+12,c.number,y));front.gap(5)
    begin={k:len(front.pages)+n for k,n in starts.items()}
    for p in front.pages:
        for _,_,_,_,cid,y in p.links:
            n=str(begin[cid]+1);p.put(RIGHT-f.width(n,10),y,10,n,1)
    return front.pages+body.pages,begin
class Writer:
    def __init__(self):self.o=[None]
    def obj(self,b=b''):self.o.append(b);return len(self.o)-1
    def set(self,n,b):self.o[n]=b
    def stream(self,s,extra=b''):
        z=zlib.compress(s);return self.obj(b'<< /Length '+str(len(z)).encode()+b' /Filter /FlateDecode '+extra+b' >>\nstream\n'+z+b'\nendstream')
    def finish(self,catalog,info):
        out=bytearray(b'%PDF-1.7\n%\xd0\xd4\xc5\xd8\n');offsets=[0]
        for i,b in enumerate(self.o[1:],1):
            offsets.append(len(out));out.extend(f'{i} 0 obj\n'.encode()+(b.encode() if isinstance(b,str) else b)+b'\nendobj\n')
        start=len(out);out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode());out.extend(b''.join(f'{o:010d} 00000 n \n'.encode() for o in offsets[1:]))
        out.extend(f'trailer\n<< /Size {len(offsets)} /Root {catalog} 0 R /Info {info} 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode());return bytes(out)
def embed(w,f,ref):
    chars=list(f.cids);gs=[f.g.get(c,f.fallback) for c in chars];m=f.m
    gm=w.stream(b'\0\0'+b''.join(g[0].to_bytes(2,'big') for g in gs));ff=w.stream(f.ttf,f'/Length1 {len(f.ttf)}'.encode());bb=' '.join(map(str,m['bbox']))
    fd=w.obj(f'<< /Type /FontDescriptor /FontName /DejaVuSerif /Flags 34 /FontBBox [{bb}] /ItalicAngle 0 /Ascent {m["ascent"]} /Descent {m["descent"]} /CapHeight 729 /StemV 80 /FontFile2 {ff} 0 R >>')
    widths=' '.join(str(g[1]) for g in gs)
    des=w.obj(f'<< /Type /Font /Subtype /CIDFontType2 /BaseFont /DejaVuSerif /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /FontDescriptor {fd} 0 R /DW 1000 /W [1 [{widths}]] /CIDToGIDMap {gm} 0 R >>')
    cmap=['/CIDInit /ProcSet findresource begin 12 dict begin begincmap','/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def','/CMapName /StudioUnicode def /CMapType 2 def','1 begincodespacerange <0000> <FFFF> endcodespacerange']
    for i in range(0,len(chars),90):
        part=chars[i:i+90];cmap.append(str(len(part))+' beginbfchar');cmap.extend(f'<{n:04X}> <{c.encode("utf-16-be").hex().upper()}>' for n,c in enumerate(part,i+1));cmap.append('endbfchar')
    cmap.append('endcmap CMapName currentdict /CMap defineresource pop end end');uni=w.stream(('\n'.join(cmap)+'\n').encode())
    w.set(ref,f'<< /Type /Font /Subtype /Type0 /BaseFont /DejaVuSerif /Encoding /Identity-H /DescendantFonts [{des} 0 R] /ToUnicode {uni} 0 R >>')
def pdf(book):
    f=Font()
    def ready(txt):
        txt=unicodedata.normalize('NFC',txt)
        if any(c not in f.g and not c.isspace() for c in txt):raise UnsupportedGlyphs()
        return txt
    book.title=ready(book.title);book.author=ready(book.author)
    for chapter in book.chapters:
        chapter.title=ready(chapter.title);chapter.volume=ready(chapter.volume)
        for scene in chapter.scenes:scene.title=ready(scene.title);scene.text=ready(scene.text)
    pages,starts=layout(book,f);w=Writer();catalog=w.obj();parent=w.obj();fontref=w.obj();outline=w.obj();refs=[w.obj() for _ in pages];oids=[w.obj() for _ in book.chapters]
    for i,p in enumerate(pages):
        if i:
            n=str(i+1);p.put((420-f.width(n,9))/2,31,9,n,1)
            if p.header:p.put(LEFT,557,8,next(f.wrap(p.header,8,RIGHT-LEFT)),1);p.rules.append((LEFT,548,RIGHT,548))
        ops=[f'q 0.60 0.40 0.24 RG 0.6 w {x} {y} m {xx} {yy} l S Q' for x,y,xx,yy in p.rules]
        ops.extend(f'BT /F {sz:g} Tf '+('0.32 g ' if tone else '0.09 g ')+f'1 0 0 1 {x:.2f} {y:.2f} Tm <{f.ids(s)}> Tj ET' for x,y,sz,s,tone in p.lines if s)
        stream=w.stream(('\n'.join(ops)+'\n').encode());ann=[]
        for x,y,xx,yy,cid,_ in p.links:
            a=w.obj(f'<< /Type /Annot /Subtype /Link /Rect [{x} {y:g} {xx} {yy:g}] /Border [0 0 0] /Dest [{refs[starts[cid]]} 0 R /Fit] >>');ann.append(f'{a} 0 R')
        w.set(refs[i],f'<< /Type /Page /Parent {parent} 0 R /MediaBox [0 0 420 595] /Resources << /Font << /F {fontref} 0 R >> >> /Contents {stream} 0 R /Annots [{" ".join(ann)}] >>')
    embed(w,f,fontref)
    for i,c in enumerate(book.chapters):
        s=f' /Parent {outline} 0 R /Dest [{refs[starts[c.number]]} 0 R /Fit]'+(f' /Prev {oids[i-1]} 0 R' if i else '')+(f' /Next {oids[i+1]} 0 R' if i+1<len(oids) else '')
        w.set(oids[i],b'<< /Title '+u(c.volume+' · '+c.title)+s.encode()+b' >>')
    w.set(outline,f'<< /Type /Outlines /First {oids[0]} 0 R /Last {oids[-1]} 0 R /Count {len(oids)} >>');w.set(parent,'<< /Type /Pages /Kids ['+' '.join(f'{n} 0 R' for n in refs)+f'] /Count {len(refs)} >>');w.set(catalog,f'<< /Type /Catalog /Pages {parent} 0 R /Lang ({book.lang}) /Outlines {outline} 0 R >>')
    return w.finish(catalog,w.obj(b'<< /Title '+u(book.title)+b' /Author '+u(book.author)+b' /Creator (AI Literary Studio) >>'))
