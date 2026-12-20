from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from build_windows import VERSION, PRODUCT, FOLDER, pe_x64, sha
from app import INSTALL_FLAG, PORTABLE_FLAG


def run():
    parser=argparse.ArgumentParser(description='Verify release bytes; optionally unpack the actual NSIS payload with trusted local 7-Zip.')
    parser.add_argument('release',type=Path)
    parser.add_argument('--nsis-checker',type=Path,help='Absolute path to a verified local 7-Zip executable')
    a=parser.parse_args()
    root=a.release.resolve()
    names={f'{FOLDER}-{VERSION}-source.zip',PRODUCT+'-portable.zip',PRODUCT+'-setup.exe',PRODUCT+'-installer.zip'}
    seen=set()
    for line in (root/'SHA256SUMS.txt').read_text('ascii').splitlines():
        h,n=line.split('  ');assert n in names and n not in seen;assert sha((root/n).read_bytes())==h;seen.add(n)
    assert seen==names
    for n in names:
        if not n.endswith('zip'):
            continue
        with zipfile.ZipFile(root/n) as z:
            assert z.testzip() is None
            for m in z.namelist():
                p=PurePosixPath(m)
                assert not p.is_absolute() and '\\' not in m and not any(x in ('.','..','credentials','projects','__pycache__','.git','Studio Library','jobs') for x in p.parts)
            if n.endswith('installer.zip'):
                assert z.read(PRODUCT+'-setup.exe')==(root/(PRODUCT+'-setup.exe')).read_bytes()
                continue
            if n.endswith('portable.zip'):
                f=FOLDER;entry=f+'/app/app.py';native=z.read(f+'/AI Literary Studio.exe')
                assert pe_x64(native) and pe_x64(z.read(f+'/runtime/pythonw.exe'))
                assert b'#!<launcher_dir>\\runtime\\pythonw.exe\n' in native and b'..\\app' in z.read(f+'/runtime/python314._pth')
                assert f+'/'+PORTABLE_FLAG in z.namelist() and f+'/'+INSTALL_FLAG not in z.namelist()
                with zipfile.ZipFile(io.BytesIO(native)) as az:
                    assert '__main__.py' in az.namelist()
            else:
                f=f'{FOLDER}-{VERSION}';entry=f+'/app.py'
            assert f+'/docs/TEST-RESULTS.txt' in z.namelist()
            with tempfile.TemporaryDirectory(prefix='studio-final-') as tmp:
                folder=Path(tmp)/'Проверка с пробелами';z.extractall(folder)
                env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONDONTWRITEBYTECODE':'1','AI_LITERARY_STUDIO_HOME':str(Path(tmp)/'temporary-library')}
                result=subprocess.check_output([sys.executable,str(folder/entry),'--self-test'],cwd=tmp,env=env)
                assert result.startswith(b'PASS:')
                stress=Path(__file__).with_name('shell_stress.py')
                result=subprocess.check_output([sys.executable,str(stress),'--app',str(folder/entry)],cwd=tmp,env=env)
                assert b'immediate quit/relaunch' in result
                if n.endswith('portable.zip'):
                    import json
                    from shell_stress import Running
                    location=folder/f/'Studio Library'
                    location.write_bytes(b'Temporary fixture: the selected data path is not a directory.')
                    result=subprocess.run([sys.executable,str(folder/entry),'--diagnose','--portable-data'],cwd=tmp,env=env,capture_output=True,check=False)
                    assert result.returncode==1 and json.loads(result.stdout)['startup_code']=='startup-portable'
                    assert not (Path(tmp)/'temporary-library').exists()
                    location.unlink()
                    instance=Running(folder/entry,location,isolated=True)
                    try:
                        assert instance.api('shell_status')['workspace_mode']=='portable'
                        book=instance.api('create_project',{'title':'Переносимая книга','idea':'Синтетическая проверка','language':'ru'})['project']
                        assert instance.api('shell_exit')['stopping']
                        assert instance.proc.wait(timeout=8)==0
                        assert location.is_dir()
                    finally:
                        instance.stop()
                    moved=Path(tmp)/'Новая папка с книгой'
                    folder.rename(moved)
                    instance=Running(moved/entry,moved/f/'Studio Library',isolated=True)
                    try:
                        assert instance.api('open_project',{'id':book['id']})['project']['title']=='Переносимая книга'
                        assert instance.api('shell_exit')['stopping']
                        assert instance.proc.wait(timeout=8)==0
                    finally:
                        instance.stop()
    print('PASS: all four SHA-256; three ZIP inventories/CRCs; exact wrapper; AMD64 GUI/interpreter; extracted source and portable smoke + process stress; portable relocation and no fallback when the chosen library is unavailable. Host interpreter only.')
    if a.nsis_checker:
        compare_installer(root, a.nsis_checker.resolve())


def compare_installer(root, checker):
    setup=root/(PRODUCT+'-setup.exe')
    portable=root/(PRODUCT+'-portable.zip')
    portable_only={PORTABLE_FLAG,'Open isolated portable library.cmd','Diagnose isolated portable library.cmd','Open isolated in web browser.cmd'}
    with tempfile.TemporaryDirectory(prefix='nsis-payload-') as tmp:
        subprocess.run([str(checker),'x','-y','-bd','-o'+tmp,str(setup)],check=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        candidates=[p for p in Path(tmp).iterdir() if (p/'app'/'app.py').is_file() and (p/'runtime'/'pythonw.exe').is_file()]
        if (Path(tmp)/'app'/'app.py').is_file():
            candidates.append(Path(tmp))
        assert len(candidates)==1
        base=candidates[0]
        assert (base/INSTALL_FLAG).is_file() and not (base/PORTABLE_FLAG).exists()
        found={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file()} - {'Uninstall.exe'}
        with zipfile.ZipFile(portable) as z:
            expected={n.removeprefix(FOLDER+'/') for n in z.namelist()} - portable_only
            assert found==expected|{INSTALL_FLAG}, sorted(found-(expected|{INSTALL_FLAG}))
            for path in expected:
                packed=z.read(FOLDER+'/'+path)
                installed=(base/path).read_bytes()
                if path=='READ FIRST.txt':
                    assert packed.startswith(installed)
                else:
                    assert packed==installed, path
    print(f'PASS: independent NSIS extraction; {len(expected)} enclosed program, UI, documentation and runtime files agree with the portable package. No installer execution claimed.')


if __name__=='__main__':
    run()
