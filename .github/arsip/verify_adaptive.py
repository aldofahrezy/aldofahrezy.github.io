"""Compare every published prediction with the independent Kaggle run."""
import csv
import io
import os
import statistics
from pathlib import Path
from fetch import fetch, download, get

def read(body):
    return list(csv.DictReader(io.StringIO(body.decode('utf8'))))

data = fetch('arsip-indonesian-search-on-miracl')
files = {f['fileName']: f for f in data.get('files', [])}
if 'adaptive_fusion.csv' not in files and 'Traceback (most recent call last)' in data.get('log', ''):
    raise RuntimeError('Inspect the Kaggle error log')
if 'adaptive_fusion.csv' not in files:
    print('Waiting for question-only predictions')
    raise SystemExit

rows = read(download(files['adaptive_fusion.csv']))
scores = {(r['case'], float(r['bm25_weight'])): float(r['ndcg'])
          for r in read(download(files['fusion_weights.csv']))}
website = {r['case']: r for r in read(get('https://aldofahrezy.github.io/results/adaptive_fusion.csv'))}
assert len(rows) == len(website) == len(set(r['case'] for r in rows)) == 960
assert len(scores) == 6720
for row in rows:
    key = row['case']
    for field in ('fold', 'bm25', 'fixed', 'adaptive', 'change'):
        assert abs(float(row[field]) - float(website[key][field])) < 1e-8, (key, field)
    assert abs(float(row['fixed']) - scores[key, .25]) < 1e-8
    assert abs(float(row['adaptive']) - scores[key, float(row['bm25'])]) < 1e-8

with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a') as f:
    print('## All 960 Kaggle predictions match the live Arsip page', file=f)
    for field in ('fixed', 'adaptive', 'change'):
        print(f"- {field} {statistics.mean(float(r[field]) for r in rows):.5f}", file=f)
with Path(os.environ['GITHUB_OUTPUT']).open('a') as f:
    print('verified=true', file=f)
