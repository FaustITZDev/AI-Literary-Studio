from __future__ import annotations
import argparse,contextlib,hashlib,io,os,subprocess,sys,tempfile,urllib.request,zipfile
from pathlib import Path,PurePosixPath
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import INSTALL_FLAG,PORTABLE_FLAG,VERSION
PRODUCT=f'AI-Literary-Studio-{VERSION}-windows-x64';FOLDER='AI-Literary-Studio'
URL='https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip'
SHA='52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964';STUB_SHA='55b21889fd3d28799b834fba3d29482e7aa1b0519864b790e3914af7cdda666b'
def sha(blob):return hashlib.sha256(blob).hexdigest()
def pe_x64(b):
    h=int.from_bytes(b[60:64],'little');return b[:2]==b'MZ' and b[h:h+4]==b'PE\0\0' and int.from_bytes(b[h+4:h+6],'little')==0x8664
def _write_zip(items,path):
    with zipfile.ZipFile(path,'w') as z:
        for name,val in sorted(items):
            info=zipfile.ZipInfo(name,(2000,1,1,0,0,0));info.create_system=0;info.external_attr=0x20
            z.writestr(info,val,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)

def zwrite(items,path):
    if not isinstance(path,(str,os.PathLike)):
        return _write_zip(items,path)
    target=Path(path)
    fd,tmp=tempfile.mkstemp(prefix='.studio-build-',dir=target.parent)
    os.close(fd)
    try:
        _write_zip(items,tmp)
        os.replace(tmp,target)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)

def appfiles():
    yield 'app/app.py',(ROOT/'app.py').read_bytes()
    for folder,suf in [('core',{'.py','.md','.json'}),('skills',{'.md','.json','.txt'}),('ui',{'.js','.svg','.html','.css','.woff2','.png','.ico'}),('exports',{'.py','.ttf','.txt','.json'})]:
        for p in (ROOT/folder).rglob('*'):
            if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and p.suffix.lower() in suf:yield 'app/'+p.relative_to(ROOT).as_posix(),p.read_bytes()
    for n in ('__init__.py','smoke.py'):yield 'app/scripts/'+n,(ROOT/'scripts'/n).read_bytes()
    for n in ('README.md','LICENSE'):yield n,(ROOT/n).read_bytes()
    for p in (ROOT/'docs').rglob('*'):
        if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.md','.txt','.png'):yield p.relative_to(ROOT).as_posix(),p.read_bytes()
    for p in (ROOT/'packaging/licenses').glob('*.txt'):yield 'licenses/'+p.name,p.read_bytes()
    yield 'licenses/DejaVu.txt',(ROOT/'exports/fonts/LICENSE-DejaVu.txt').read_bytes()
    yield 'Studio-package.txt', b'AI Literary Studio desktop package\r\n'
    yield 'Open in web browser.cmd',b'@echo off\r\nif not exist "%~dp0runtime\\pythonw.exe" (echo Extract the whole ZIP first. & pause & exit /b 2)\r\nstart "" "%~dp0runtime\\pythonw.exe" "%~dp0app\\app.py" --browser\r\n'
    yield 'Studio diagnostics.cmd',b'@echo off\r\nif not exist "%~dp0runtime\\python.exe" (echo Extract the whole ZIP first. & pause & exit /b 2)\r\n"%~dp0runtime\\python.exe" "%~dp0app\\app.py" --diagnose\r\nif errorlevel 1 echo Check the error code above; no books were removed.\r\npause\r\n'
    yield 'READ FIRST.txt',('Распакуйте архив целиком в короткую папку. Запуск: AI Literary Studio.exe. Если окно не открылось, попробуйте Open in web browser.cmd или Studio diagnostics.cmd. Руководство: docs/GUIDE-RU.md.\r\n\r\nExtract the whole ZIP into a short folder. Double-click AI Literary Studio.exe. If no window opens, try Open in web browser.cmd or Studio diagnostics.cmd. See docs/GUIDE-EN.md.\r\n').encode('utf-8-sig')
    if (ROOT/'packaging/windows/studio.ico').exists():yield 'AI Literary Studio.ico',(ROOT/'packaging/windows/studio.ico').read_bytes()
def removal_manifest(names, macro):
    paths=list(map(PurePosixPath,names))
    if any(p.is_absolute() or '\\' in str(p) or any(t in ('.','..') for t in p.parts) for p in paths):
        raise ValueError('Unsafe program inventory.')
    dirs=sorted({parent for p in paths for parent in p.parents if str(parent)!='.'},key=lambda p:(-len(p.parts),str(p)))
    win=lambda p:str(p).replace('/',chr(92)).replace('$','$$')
    return '\n'.join([f'!macro {macro} BASE',*(f'  Delete "${{BASE}}{chr(92)}{win(p)}"' for p in sorted(paths)),
                      *(f'  RMDir "${{BASE}}{chr(92)}{win(p)}"' for p in dirs),'!macroend',''])

def installer_defines(stage, output, prefix):
    paths = {
        'STUDIO_FILES': stage / '*',
        'STUDIO_ICON': stage / 'AI Literary Studio.ico',
        'STUDIO_LICENSE': stage / 'LICENSE',
        'UNINSTALL_MANIFEST': stage.parent / 'uninstall-files.nsh',
        'LEGACY_MANIFEST': stage.parent / 'legacy-files.nsh',
        'OUTPUT': output,
        'VERSION': VERSION,
    }
    return [f'{prefix}{key}={value}' for key, value in paths.items()]


def main():
    a=argparse.ArgumentParser(description='Build a relocatable Windows x64 distribution. --runtime uses a verified local archive offline.');a.add_argument('--runtime',type=Path);a.add_argument('--out',type=Path,default=ROOT/'dist');a.add_argument('--stage',type=Path);a.add_argument('--installer',action='store_true');a.add_argument('--makensis',default='makensis');o=a.parse_args()
    if o.runtime:archive=o.runtime.read_bytes()
    else:
        with urllib.request.urlopen(URL,timeout=60) as r:archive=r.read(25_000_000)
    if sha(archive)!=SHA:raise SystemExit('Wrong Windows runtime SHA-256.')
    stub=(ROOT/'packaging/windows/distlib-w64.exe').read_bytes()
    if sha(stub)!=STUB_SHA or not pe_x64(stub):raise SystemExit('Wrong GUI launcher.')
    items=dict(appfiles())
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for n in z.namelist():
            if PurePosixPath(n).name!=n or z.getinfo(n).is_dir():raise ValueError('Unexpected CPython layout.')
            items['runtime/'+n]=z.read(n)
    assert pe_x64(items['runtime/pythonw.exe'])
    items['runtime/python314._pth']=b'python314.zip\r\n.\r\n..\\app\r\n'
    entry="""import sys
try:
    from app import main
    code=main()
except Exception:
    if '--self-test' not in sys.argv:
        from ctypes import windll
        windll.user32.MessageBoxW(None,"Extract the whole ZIP or reinstall. If it still fails, run Studio diagnostics.cmd. / Распакуйте весь архив или переустановите. Если ошибка повторится, запустите Studio diagnostics.cmd.","AI Literary Studio • startup-unknown",16)
    code=1
raise SystemExit(code)
"""
    z=io.BytesIO();zwrite([('__main__.py',entry.encode())],z);items['AI Literary Studio.exe']=stub+b'#!<launcher_dir>\\runtime\\pythonw.exe\n'+z.getvalue()
    o.out.mkdir(parents=True,exist_ok=True)
    target=o.out/(PRODUCT+'-portable.zip')
    portable=dict(items)
    portable[PORTABLE_FLAG]=b'Use the main EXE for the normal shared library, or the isolated launcher for a library beside this copy.\r\n'
    portable['Open isolated portable library.cmd']=b'@echo off\r\nif not exist "%~dp0AI Literary Studio.exe" (echo Extract the entire ZIP first. & pause & exit /b 2)\r\nstart "" "%~dp0AI Literary Studio.exe" --portable-data\r\n'
    portable['Diagnose isolated portable library.cmd']=b'@echo off\r\nif not exist "%~dp0runtime\\python.exe" (echo Extract the entire ZIP first. & pause & exit /b 2)\r\n"%~dp0runtime\\python.exe" "%~dp0app\\app.py" --diagnose --portable-data\r\npause\r\n'
    portable['Open isolated in web browser.cmd']=b'@echo off\r\nif not exist "%~dp0AI Literary Studio.exe" (echo Extract the entire ZIP first. & pause & exit /b 2)\r\nstart "" "%~dp0AI Literary Studio.exe" --browser --portable-data\r\n'
    note='\r\nИзолированная библиотека рядом с программой: Open isolated portable library.cmd. Это отдельная папка Studio Library, без автоматического копирования книг.\r\nFor a separate library beside this copy: Open isolated portable library.cmd. Existing books are not moved or copied.\r\n'
    portable['READ FIRST.txt']+=note.encode('utf-8')
    zwrite([(FOLDER+'/'+n,d) for n,d in portable.items()],target)
    print(target.name,target.stat().st_size,sha(target.read_bytes()),flush=True)
    items[INSTALL_FLAG]=b'Per-user installer: use the stable workspace guard, including custom data directories.\r\n'
    if o.stage or o.installer:
        with tempfile.TemporaryDirectory() as working:
            stage=o.stage or Path(working)/'stage';stage.mkdir(parents=True,exist_ok=True)
            if any(stage.iterdir()):raise ValueError('Use an empty staging directory.')
            for n,d in items.items():
                p=stage/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(d)
            if o.installer:
                manifest=removal_manifest(list(items)+['Uninstall.exe'],'CleanKnown')
                (stage.parent/'uninstall-files.nsh').write_text(manifest,encoding='utf-8-sig')
                legacy=(ROOT/'packaging/windows/legacy-1.0-inventory.txt').read_text('utf-8').splitlines()
                legacy=[line for line in legacy if line and not line.startswith('#')]
                (stage.parent/'legacy-files.nsh').write_text(removal_manifest(legacy,'CleanLegacy'),encoding='utf-8-sig')
                setup=(o.out/(PRODUCT+'-setup.exe')).resolve();pre='/D' if os.name=='nt' else '-D'
                fd, pending=tempfile.mkstemp(prefix='.studio-setup-',suffix='.exe',dir=setup.parent)
                os.close(fd)
                try:
                    arguments = installer_defines(stage.resolve(), pending, pre)
                    subprocess.run([o.makensis, *arguments, str(ROOT/'packaging/windows/setup.nsi')], check=True)
                    b=Path(pending).read_bytes()
                    if len(b)<1024**2 or b[:2]!=b'MZ':raise ValueError('Setup output is not a complete PE package.')
                    os.replace(pending,setup)
                finally:
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink(pending)
                print(setup.name,len(b),sha(b));wrap=o.out/(PRODUCT+'-installer.zip')
                note=('Распакуйте и запустите '+setup.name+'. Сборка не подписана. Проверьте контрольную сумму; не отключайте защиту Windows.\r\nExtract and run the enclosed per-user installer. Unsigned; verify the SHA-256 first.\r\nSHA-256: '+sha(b)+'\r\n').encode('utf-8-sig')
                zwrite([(setup.name,b),('READ FIRST.txt',note)],wrap);print(wrap.name,wrap.stat().st_size,sha(wrap.read_bytes()))
if __name__=='__main__':main()
