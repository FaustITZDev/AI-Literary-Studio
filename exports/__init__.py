from .model import book_from,filename
from .bookfiles import epub,docx,fb2,bundle,textfile
from .pdf import pdf
FORMATS={'epub':('application/epub+zip',epub),'fb2':('application/x-fictionbook+xml',fb2),'docx':('application/vnd.openxmlformats-officedocument.wordprocessingml.document',docx),'pdf':('application/pdf',pdf),'txt':('text/plain; charset=utf-8',lambda b:textfile(b,False)),'md':('text/markdown; charset=utf-8',lambda b:textfile(b,True)),'bundle':('application/zip',bundle)}
COVER_FORMATS = frozenset({'epub','fb2','docx'})
def export_book(project,format,*,language=None,volume=None,approved_only=False,cover=None):
    if not isinstance(format,str):raise ValueError('Unsupported export format.')
    f=format.lower();f={'markdown':'md','text':'txt','zip':'bundle'}.get(f,f)
    if f not in FORMATS:raise ValueError('Unsupported export format.')
    b=book_from(project,language,volume,approved_only,cover=cover if f in COVER_FORMATS else None);mime,fn=FORMATS[f]
    return filename(b.title+(' - '+b.chapters[0].volume if volume not in (None,'') else ''))+'.'+('zip' if f=='bundle' else f),mime,fn(b)
