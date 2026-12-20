import re,shutil,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from exports import FORMATS,export_book
def run():
    p={'id':'long','title':'Черновой многотомник','author':'Тест','language':'ru','scenes':[]}
    sample='Снег лежал на мосту. Дежурная перевернула последнюю страницу и повернула ключ. '
    for i in range(150):
        p['scenes'].append(dict(volume=str(i//50+1),chapter=str(i//5+1),title=f'Сцена {i+1}',text='\n\n'.join((sample*5).strip() for _ in range(12))+f'\n\nМаркер {i+1}.',status='final'))
    print('3 volumes / 30 chapters / 150 scenes /',sum(len(s['text'].split()) for s in p['scenes']),'words')
    with tempfile.TemporaryDirectory() as d:
        for f in FORMATS:
            start=time.monotonic();_,_,blob=export_book(p,f);print(f,len(blob),'bytes',f'{time.monotonic()-start:.2f} s')
            if f=='pdf':
                n=len(re.findall(rb'/Type /Page\b',blob));print('A5 PDF pages:',n);assert n>200
                if shutil.which('pdftotext'):
                    file=Path(d)/'proof.pdf';file.write_bytes(blob);text=subprocess.check_output(['pdftotext','-f',str(n),'-l',str(n),'-enc','UTF-8',str(file),'-']).decode('utf-8');assert 'Маркер 150.' in text;print('Last scene marker preserved.')
if __name__=='__main__':run()
