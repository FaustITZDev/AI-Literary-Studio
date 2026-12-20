from __future__ import annotations

import base64
import binascii
import functools
import re
import struct
import zlib
from . import storage as st

MAX_UPLOAD = 5 * 1024**2
MAX_PIXELS = 16_000_000
MAX_EDGE = 6000
MAX_FILES = 20
MAX_STORAGE = 32 * 1024**2
ASSET_NAME = re.compile(r"[a-f0-9]{64}\.(?:png|jpg)\Z")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
DIMENSIONS = (360, 540)
PALETTES = [
    ("deep-water", (16,45,57), (30,70,72), (221,177,106)),
    ("mulberry", (51,21,31), (86,40,47), (223,171,122)),
    ("pine", (23,44,37), (47,71,48), (210,183,117)),
    ("blue-hour", (28,34,65), (51,56,89), (226,196,141)),
    ("sepia", (57,37,35), (86,60,46), (232,196,145)),
    ("distant-sky", (39,42,57), (62,59,80), (224,179,156)),
]


def _bad():
    return ValueError("Invalid or unsupported cover image. Use a still PNG or JPEG under five MiB.")


def _dimensions(w,h):
    if not 1<=w<=MAX_EDGE or not 1<=h<=MAX_EDGE or w*h>MAX_PIXELS:
        raise ValueError("Cover dimensions are too large. Limit: 6000 pixels per edge and 16 megapixels.")


def _chunk(name,data):
    return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data)&0xffffffff)


def _row_plan(w,h,depth,channels,interlace):
    if not interlace:
        return [((w*depth*channels+7)//8+1,h)]
    result=[]
    for a,b,dx,dy in ((0,0,8,8),(4,0,8,8),(0,4,4,8),(2,0,4,4),(0,2,2,4),(1,0,2,2),(0,1,1,2)):
        cols=(w-a+dx-1)//dx
        rows=(h-b+dy-1)//dy
        if cols and rows:
            result.append(((cols*depth*channels+7)//8+1,rows))
    return result


def _png(data):
    pos=8; chunks=[]; parts=[]; seen=set(); still_data=False; after_data=False
    w=h=depth=color=interlace=channels=0
    allowed_depth={0:{1,2,4,8},2:{8},3:{1,2,4,8},4:{8},6:{8}}
    while pos+12<=len(data):
        size=struct.unpack_from(">I",data,pos)[0];tag=data[pos+4:pos+8];end=pos+12+size
        if size>MAX_UPLOAD or end>len(data) or not re.fullmatch(rb"[A-Za-z]{4}",tag):
            raise _bad()
        payload=data[pos+8:end-4]
        if (zlib.crc32(tag+payload)&0xffffffff)!=struct.unpack_from(">I",data,end-4)[0]:
            raise _bad()
        pos=end
        if tag in {b"acTL",b"fcTL",b"fdAT"}:
            raise ValueError("Animated covers are not supported. Choose a still image.")
        if not seen and tag!=b"IHDR":
            raise _bad()
        if tag==b"IHDR":
            if seen or len(payload)!=13:
                raise _bad()
            w,h,depth,color,compression,filter_method,interlace=struct.unpack(">IIBBBBB",payload)
            _dimensions(w,h)
            if depth not in allowed_depth.get(color,()) or compression or filter_method or interlace not in (0,1):
                raise ValueError("PNG must use a supported 8-bit-or-smaller color format.")
            channels={0:1,2:3,3:1,4:2,6:4}[color]
            chunks.append(_chunk(tag,payload))
        elif tag==b"PLTE":
            if tag in seen or still_data or color in {0,4} or not 0<len(payload)<=768 or len(payload)%3:
                raise _bad()
            if color==3 and len(payload)//3>1<<depth:
                raise _bad()
            chunks.append(_chunk(tag,payload))
        elif tag==b"tRNS":
            if tag in seen or still_data or color not in {0,2,3} or (
                not (b"PLTE" in seen and 0<len(payload)<=256) if color==3 else len(payload)!={0:2,2:6}[color]):
                raise _bad()
            chunks.append(_chunk(tag,payload))
        elif tag==b"IDAT":
            if after_data or (color==3 and b"PLTE" not in seen):
                raise _bad()
            still_data=True
            parts.append(payload)
        elif tag==b"IEND":
            if not still_data or size or pos!=len(data):
                raise _bad()
            widths=_row_plan(w,h,depth,channels,interlace)
            expected=sum(size*rows for size,rows in widths)
            try:
                decode=zlib.decompressobj()
                raw=decode.decompress(b"".join(parts),expected+1)
            except zlib.error:
                raise _bad() from None
            if len(raw)!=expected or not decode.eof or decode.unused_data or decode.unconsumed_tail:
                raise _bad()
            i=0
            for stride,rows in widths:
                if any(c>4 for c in raw[i:i+stride*rows:stride]):
                    raise _bad()
                i+=stride*rows
            return PNG_MAGIC+b"".join(chunks)+_chunk(b"IDAT",b"".join(parts))+_chunk(b"IEND",b""),w,h
        elif tag[:1].isupper():
            raise _bad()
        if still_data and tag!=b"IDAT":
            after_data=True
        seen.add(tag)
    raise _bad()


def _jpeg(data):
    pos=2;out=[data[:2]];w=h=0;sos=0;components=set()
    while pos<len(data):
        start=pos
        if data[pos]!=255:
            raise _bad()
        while pos<len(data) and data[pos]==255:
            pos+=1
        if pos==len(data):
            raise _bad()
        marker=data[pos];pos+=1
        if marker==0xd9:
            if not sos or pos!=len(data):
                raise _bad()
            return b"".join(out)+b"\xff\xd9",w,h
        if marker not in {0xc0,0xc1,0xc2,0xc4,0xda,0xdb,0xdd,0xfe,*range(0xe0,0xf0)} or pos+2>len(data):
            raise _bad()
        size=struct.unpack_from(">H",data,pos)[0]
        if size<2 or pos+size>len(data):
            raise _bad()
        body=data[pos+2:pos+size]
        pos+=size
        if marker in {0xc0,0xc1,0xc2}:
            if w or len(body)<6 or body[0]!=8:
                raise _bad()
            h,w=struct.unpack_from(">HH",body,1)
            _dimensions(w,h)
            n=body[5]
            components=set(body[6::3])
            if n not in (1,3,4) or len(body)!=6+3*n or len(components)!=n:
                raise _bad()
        if marker==0xda:
            n=body[0] if body else 0
            if not w or n not in (1,2,3,4) or len(body)!=4+2*n or not set(body[1:1+2*n:2])<=components:
                raise _bad()
            sos+=1
            if sos>64:
                raise _bad()
            while True:
                k=data.find(b"\xff",pos)
                if k<0 or k+1==len(data):
                    raise _bad()
                m=data[k+1]
                if m==0xff:
                    pos=k+1
                elif m==0x00 or 0xd0<=m<=0xd7:
                    pos=k+2
                else:
                    pos=k
                    break
        if marker<0xe0 or (marker==0xe0 and body.startswith(b"JFIF\x00") and len(body)==14) or (
            marker==0xee and body.startswith(b"Adobe") and len(body)==12):
            out.append(data[start:pos])
    raise _bad()


def inspect(data,mime=None):
    if not isinstance(data,bytes) or not 0<len(data)<=MAX_UPLOAD:
        raise _bad()
    if data.startswith(PNG_MAGIC):
        image,w,h=_png(data); detected,ext="image/png","png"
    elif data.startswith(b"\xff\xd8"):
        image,w,h=_jpeg(data); detected,ext="image/jpeg","jpg"
    else:
        raise _bad()
    if mime not in (None,"","application/octet-stream",detected,"image/jpg" if ext=="jpg" else detected):
        raise ValueError("The chosen file does not match the indicated cover type.")
    return image,{"mime":detected,"extension":ext,"width":w,"height":h,"sha256":st.byte_hash(image)}


def _asset_dir(base):
    return st.safe_child(base,"cover")


def _filename(meta):
    name=meta["sha256"]+"."+meta["extension"]
    if not ASSET_NAME.fullmatch(name):
        raise _bad()
    return name


def prepare(d):
    encoded=d.get("content_b64")
    if not isinstance(encoded,str) or not 0<len(encoded)<=4*((MAX_UPLOAD+2)//3):
        raise _bad()
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):
        raise _bad() from None
    content,meta=inspect(raw,d.get("mime"))
    display=st.string(d.get("filename") or "cover."+meta["extension"],300,True)
    display=re.split(r"[/\\]",display)[-1].strip()
    if not display or any(ord(c)<32 for c in display):
        raise ValueError("Invalid display name for the cover.")
    meta.update(kind="custom",filename=display)
    return content,meta


def install(p,prepared):
    content,meta=prepared
    base=_asset_dir(st.project_dir(p["id"]))
    target=st.safe_child(base,_filename(meta))
    if not target.exists():
        existing=[st.safe_child(base,f.name) for f in base.iterdir() if ASSET_NAME.fullmatch(f.name)] if base.exists() else []
        if len(existing)>=MAX_FILES or sum(f.stat().st_size for f in existing)+len(content)>MAX_STORAGE:
            raise ValueError("Cover history is full. Existing artwork and versions were not removed.")
        st.atomic(target,content)
    elif st.file_hash(target)!=meta["sha256"]:
        raise ValueError("The stored cover file differs from its verified content. Restore the project backup.")
    p["cover"]=meta
    return meta


@functools.lru_cache(maxsize=32)
def _ornament(index,variant):
    name,dark,light,line=PALETTES[index]
    w,h=DIMENSIONS
    pixels=bytearray()
    for y in range(h):
        pixels.append(0)
        for x in range(w):
            u=x-w//2;v=y-h//2;k=(y*88+x*12)/(h*88+w*12)
            base=tuple(round(a+(b-a)*k) for a,b in zip(dark,light))
            border=(abs(u)==w//2-24 and 25<y<h-25) or (y in (25,h-26) and abs(u)<w//2-24)
            radius=112+variant*3
            frame=u*u+(v+45)*(v+45)
            ring=abs(frame-radius*radius)<radius or abs(frame-(radius-17)*(radius-17))<radius//2
            rays=75<y<h-75 and abs(u)<w//2-34 and ((u*5+v*(variant+2))%59<2) and frame>radius*radius
            diamond=abs(abs(u)*2+abs(v-14)-109)<2
            c=line if border or diamond or ring else tuple((7*a+b)//8 for a,b in zip(base,line)) if rays else base
            pixels.extend(c)
    raw=struct.pack(">IIBBBBB",w,h,8,2,0,0,0)
    return name,PNG_MAGIC+_chunk(b"IHDR",raw)+_chunk(b"IDAT",zlib.compress(bytes(pixels),7))+_chunk(b"IEND",b"")


def _design(p):
    seed=int(st.digest(["ornament-v1",p["id"]])[:10],16)
    return seed%len(PALETTES),(seed//len(PALETTES))%4


def public(p):
    if p.get("cover"):
        return dict(p["cover"])
    palette,_=_design(p)
    return {"kind":"default","theme":PALETTES[palette][0],"mime":"image/png","extension":"png",
            "width":DIMENSIONS[0],"height":DIMENSIONS[1],"filename":"Studio ornament.png"}


def active_asset(project,default=False):
    meta=public(project)
    if meta["kind"]=="default":
        if not default:
            return None
        _,data=_ornament(*_design(project))
        return {**meta,"sha256":st.byte_hash(data),"data":data}
    target=st.safe_child(_asset_dir(st.project_dir(project["id"])),_filename(meta))
    raw=st._bytes(target,MAX_UPLOAD)
    if st.byte_hash(raw)!=meta["sha256"]:
        raise ValueError("Cover asset changed. Restore the original artwork or assign it again.")
    data,actual=inspect(raw,meta["mime"])
    if (actual["width"],actual["height"],actual["sha256"])!=(meta["width"],meta["height"],meta["sha256"]):
        raise ValueError("Cover metadata does not match verified image.")
    return {**meta,"data":data}


def get(project):
    val=active_asset(project,default=True)
    return {"cover":{k:v for k,v in val.items() if k!="data"},"mime":val["mime"],
            "content_b64":base64.b64encode(val["data"]).decode("ascii")}


def validate_assets(project_folder,project_manifest):
    folder=_asset_dir(project_folder); files=list(folder.iterdir()) if folder.exists() else []
    if len(files)>MAX_FILES or any(not ASSET_NAME.fullmatch(f.name) for f in files):
        raise ValueError("Invalid cover asset list.")
    size=0;verified={}
    for f in files:
        f=st.safe_child(folder,f.name)
        raw=st._bytes(f,MAX_UPLOAD);size+=len(raw)
        if size>MAX_STORAGE:
            raise ValueError("Cover asset history exceeds its limit.")
        data,info=inspect(raw)
        if f.name!=_filename(info) or data!=raw:
            raise ValueError("Cover asset identity does not match.")
        verified[f.name]=info
    meta=project_manifest.get("cover")
    if meta is not None:
        if not isinstance(meta,dict) or meta.get("kind")!="custom":
            raise ValueError("Invalid cover metadata.")
        actual=verified.get(_filename(meta))
        if actual is None or any(meta.get(k)!=v for k,v in actual.items()):
            raise ValueError("The active cover image is missing or does not match its format.")

    return verified
