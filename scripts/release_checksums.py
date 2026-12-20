from pathlib import Path
from build_windows import PRODUCT,VERSION,sha
import sys
p=Path(sys.argv[1]);names=[f'AI-Literary-Studio-{VERSION}-source.zip',PRODUCT+'-portable.zip',PRODUCT+'-setup.exe',PRODUCT+'-installer.zip'];t=''.join(sha((p/n).read_bytes())+'  '+n+'\n' for n in names)
(p/'SHA256SUMS.txt').write_text(t,'ascii',newline='\n');print(t,end='')
