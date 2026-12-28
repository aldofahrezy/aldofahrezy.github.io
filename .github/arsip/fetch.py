"""Fetch only public results. No Kaggle token or local files are needed."""
import json,sys,subprocess,os
from pathlib import Path
from urllib.parse import urlsplit

def get(url,*extra):
    return subprocess.check_output(['curl','--proto','=https','--max-time','60','--retry','3','-fsSL',*extra,url])

def fetch(slug):
    body=json.dumps(dict(userName='aldofhrzy',kernelSlug=slug))
    return json.loads(get('https://api.kaggle.com/v1/kernels.KernelsApiService/ListKernelSessionOutput',
                          '-H','Content-Type: application/json','-d',body))

def download(file):
    assert urlsplit(file['url']).hostname in ('www.kaggleusercontent.com','kaggleusercontent.com')
    return get(file['url'])

if __name__=='__main__':
    data=fetch('arsip-indonesian-search-on-miracl')
    log=data.get('log','')
    if not data.get('files'):
        if 'Traceback (most recent call last)' in log:
            sys.exit('Kaggle failed. Inspect the notebook log.')
        print('Waiting for public Kaggle results.')
        sys.exit(0)
    assert 'Questions 960' in log and 'Inference device' in log and 'torch.float16' in log
    folder=Path('public/results')
    folder.mkdir(parents=True,exist_ok=True)
    for name in ['arsip_audit.csv','ranking_scores.csv']:
        f=next(f for f in data['files'] if f['fileName']==name)
        (folder/name).write_bytes(download(f))
    with open(os.environ['GITHUB_OUTPUT'],'a') as stream:
        print('ready=true',file=stream)
