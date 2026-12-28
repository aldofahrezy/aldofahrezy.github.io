"""Check the public notebook rerun without publishing unverified results."""
import csv
import io
import os
import statistics
from pathlib import Path
from fetch import fetch, download

def rows(file):
    return csv.DictReader(io.StringIO(download(file).decode('utf-8')))

data=fetch('arsip-indonesian-search-on-miracl')
files={f['fileName']: f for f in data.get('files',[])}
if 'fusion_weights.csv' not in files:
    if 'Traceback (most recent call last)' in data.get('log',''):
        raise RuntimeError('Inspect the Kaggle notebook error log')
    print('Waiting for version 7 outputs')
    raise SystemExit
assert 'Questions 960' in data['log'] and 'Inference device' in data['log']
weights=[0,.1,.25,.5,.75,.9,1]
scores={w:{} for w in weights}
for r in rows(files['fusion_weights.csv']):
    k,w,n=int(r['case']),float(r['bm25_weight']),float(r['ndcg'])
    assert k not in scores[w] and 0<=n<=1.00000001
    scores[w][k]=n
gaps={int(r['case']):float(r['gap']) for r in rows(files['fusion_gaps.csv'])}
assert len(gaps)==960
for k,gap in gaps.items():
    assert abs(scores[0][k]-scores[.5][k]-gap)<1e-7
for w in weights:
    assert scores[w].keys()==gaps.keys()
with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a') as f:
    print('## Arsip · 960 questions at each of seven BM25 weights',file=f)
    print('| BM25 share | Mean nDCG@10 |\n|---|---|',file=f)
    for w in weights:
        print(f'| {w:.0%} | {statistics.mean(scores[w].values()):.5f} |',file=f)
    print('\n[Read the notebook](https://www.kaggle.com/code/aldofhrzy/arsip-indonesian-search-on-miracl) · [Inspect examples](https://aldofahrezy.github.io/studies/arsip/#fusion)',file=f)
with Path(os.environ['GITHUB_OUTPUT']).open('a') as f:
    print('verified=true',file=f)
