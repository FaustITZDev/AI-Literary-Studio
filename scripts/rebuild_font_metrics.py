from pathlib import Path
import json
from fontTools.ttLib import TTFont
p=Path(__file__).resolve().parents[1]/'exports/fonts';f=TTFont(p/'DejaVuSerif.ttf');h=f['head'];s=lambda n:round(1000*n/h.unitsPerEm)
out={'bbox':[s(getattr(h,x)) for x in ('xMin','yMin','xMax','yMax')],'ascent':s(f['hhea'].ascent),'descent':s(f['hhea'].descent),'glyphs':{str(k):[f.getGlyphID(n),s(f['hmtx'][n][0])] for k,n in f.getBestCmap().items()}}
(p/'metrics.json').write_text(json.dumps(out,sort_keys=True,separators=(',',':'))+'\n',encoding='utf-8')
