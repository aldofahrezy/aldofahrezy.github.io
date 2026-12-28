"""Build a narrowly scoped update to the published static Arsip page."""
import json,re,os
from pathlib import Path
import pandas as pd
import numpy as np
from compare import build

root=Path('site')
page=root/'studies/arsip/index.html'
out=Path('public/results')
old=pd.read_csv(root/'results/ranking_scores.csv')
new=pd.read_csv(out/'ranking_scores.csv')
def scores(df):
    return df.pivot(index='query',columns='method',values='ndcg10').sort_index()
pd.testing.assert_frame_equal(scores(old),scores(new),atol=1e-8,rtol=1e-8)
assert len(new)==2880 and new.ms.ge(0).all() and np.isfinite(new.ms).all()
audit=pd.read_csv(out/'arsip_audit.csv')
assert audit.score.between(0,1.00000001).all() and audit.miss.isin([0,1]).all()
Path('src/data').mkdir(parents=True,exist_ok=True)
build('arsip')
data=json.loads(Path('src/data/arsip-comparison.json').read_text())
full=data[0]
assert sum(v['comparisons'][0]['counts'][0]+sum(v['comparisons'][0]['counts'][1:]) for v in data[1:])==960
assert full['models']==['BM25','BGE 64','BGE 512','Hybrid']
for comp in full['comparisons']: assert sum(comp['counts'])==960
s=page.read_text()
def replace(pattern,sub,n=1):
    global s
    s,count=re.subn(pattern,sub,s)
    assert count==n,(pattern,count)
replace(r'For this CPU run I drew .*?smaller sample\.', 'To see whether the same answers rise to the top, I gave all four methods the same judged passages for each of the 960 Indonesian questions. I ran the BGE-M3 encoder on a Kaggle GPU and checked every BM25 score against the earlier lexical comparison.')
replace(r'(<script type="application/json">).*?</script>',lambda m:m[1]+json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')+'</script>')
replace('All 96 sampled questions','All 960 questions')
means=audit.groupby('model').score.mean()
miss=audit.groupby('model').miss.sum()
times=new.groupby('method').ms.quantile(.95)
def bar(match):
    kind,name=match[1],match[2]
    meter=kind=='meter'
    width=100*(means[name] if meter else times[name]/times.max())
    value=f'{means[name]:.3f}' if meter else f'{times[name]:.2f} ms'
    return re.sub(r'(<b[^>]*>).*?</b>',lambda m:m[1]+value+'</b>',
                  re.sub('width:[0-9.]+%',f'width:{width}%',match[0]))
replace(r'<div class="(meter|latency)"[^>]*><span[^>]*>([^<]+)</span>.*?</b></div>',bar,7)
replace('It also answered queries fastest in this run, with a 95th percentile of .*? for fusion\\.',
        f'For a sense of CPU cost, the 95th percentile was {times["BM25"]:.2f} ms per query for BM25, {times["Character"]:.2f} ms for character matching and {times["Fusion"]:.2f} ms for fusion.')
w,t,l=full['comparisons'][0]['counts']
b,c,h=means['BGE 64'],means['BGE 512'],means.Hybrid
lo,hi=full['comparisons'][2]['ci']
conclusion=('Since that interval includes zero, I’d want fresh questions before choosing between the two on the strength of this gap.' if lo<=0<=hi else 'The interval favors '+('the longer encoder alone' if lo>0 else 'the hybrid')+' on these judged shortlists.')
first=f'Across all 960 questions, BGE-M3 averaged {b:.3f} nDCG@10 with a 64-token passage limit and {c:.3f} with 512 tokens. To put those scores in perspective, BM25 averaged {means.BM25:.3f} on the same questions. The longer encoder beat BM25 on {w} questions, tied on {t} and fell behind on {l}. Select BM25 above to see where the two disagreed most.'
second=f'Could the words BM25 picked up help the longer encoder? Combining their rankings gave the hybrid an average of {h:.3f}. It put an irrelevant passage first on {int(miss.Hybrid)} questions, compared with {int(miss["BGE 512"])} for the encoder alone. Select Hybrid above to see the 95% interval for the difference in nDCG@10 between the encoder and the hybrid. {conclusion}'
replace(r'Where extra context helped</h3>(<p[^>]*>).*?</p>(<p[^>]*>).*?</p>',lambda m:'How the rankings changed across 960 questions</h3>'+m[1]+first+'</p>'+m[2]+second+'</p>')
assert '96 sampled' not in s and '96 of the 960' not in s
assert json.loads(re.search('<script type="application/json">(.*?)</script>',s)[1])==data
page.write_text(s)
for name in ['arsip_audit.csv','ranking_scores.csv']:
    (root/'results'/name).write_bytes((out/name).read_bytes())
with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
    print('## Arsip GPU evaluation\n',first,'\n\n',second,file=f)
