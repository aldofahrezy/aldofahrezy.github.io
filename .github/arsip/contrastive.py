"""Check the public Kaggle run and render its paired comparisons."""
import csv, html, io, math, os, re, sys
from pathlib import Path
from fetch import fetch, download

def stage():
    data=fetch('arsip-indonesian-search-on-miracl')
    log=data.get('log','')
    if 'Traceback (most recent call last)' in log:
        raise RuntimeError('Kaggle failed. Inspect the notebook log.')
    files={f['fileName']:f for f in data.get('files',[])}
    needed=['contrastive.csv','mined_pairs.csv','training_loss.csv','arsip_audit.csv']
    if not set(needed)<=files.keys():
        print('Waiting for contrastive training on Kaggle')
        return
    for name in needed:
        Path(name).write_bytes(download(files[name]))
    with open(os.environ['GITHUB_OUTPUT'],'a') as out:
        print('ready=true',file=out)

def read(path):
    with open(path) as f:
        return list(csv.DictReader(f))

def publish(site):
    import numpy as np
    results=site/'results'
    baseline={int(r['case']):r for r in read(results/'arsip_audit.csv') if r['model']=='BGE 512'}
    current={int(r['case']):r for r in read('arsip_audit.csv') if r['model']=='BGE 512'}
    pairs=read('mined_pairs.csv')
    assert len(pairs)==len({int(r['qid']) for r in pairs})==3426
    assert all(int(r['qid']) not in baseline and r['positive'] not in (r['random'],r['hard'])
               and float(r['hard_sim'])>=float(r['random_sim']) for r in pairs)
    losses=read('training_loss.csv')
    assert len(losses)==math.ceil(len(pairs)/8)
    assert all(math.isfinite(float(r[k])) for r in losses for k in ('random','hard'))
    rows=read('contrastive.csv')
    ids=[int(r['case']) for r in rows]
    assert len(ids)==len(set(ids))==960 and set(ids)==set(current)==set(baseline)
    scores={k:np.array([float(r[k]) for r in rows]) for k in ['vanilla','random','hard']}
    assert all(np.all((0<=v)&(v<=1.00000001)) for v in scores.values())
    for i,k in enumerate(ids):
        assert baseline[k]['question']==current[k]['question']
        assert all(current[k][f]==baseline[k][f] for f in ('pool','relevant'))
        assert abs(scores['vanilla'][i]-float(current[k]['score']))<1e-8
    means={k:v.mean() for k,v in scores.items()}
    scale=max(0,math.floor(100*min(means.values()))/100-.01)
    end=min(1,math.ceil(100*max(means.values()))/100+.01)
    s=f'<p><strong>Mean nDCG@10 across 960 questions</strong><br>The bars run from {scale:.2f} to {end:.2f}. Higher scores mean the relevant passages appeared closer to the top.</p>'
    for name,m in means.items():
        width=100*(m-scale)/(end-scale)
        s+=f'<div class="ft-row {name}">{name.title()}<span><i style="width:{width:.3f}%"></i></span><b>{m:.5f}</b></div>'
    same=sum(r['random']==r['hard'] for r in pairs)
    s+=f'<p>Of the 3,426 training questions, {same:,} drew the same wrong passage in both runs. The rest let us test whether choosing a harder passage helped.</p>'
    for ref in ['vanilla','random']:
        d=scores['hard']-scores[ref]
        wins=int(sum(d>1e-8))
        losses=int(sum(d< -1e-8))
        lo,hi=np.quantile(np.random.default_rng(42).choice(d,(2000,len(d))).mean(axis=1),[.025,.975])
        verdict='The interval crosses zero, so I can’t tell which approach has the edge.' if lo<=0<=hi else ('The interval favours hard negatives.' if lo>0 else 'The interval favours the '+ref+' model.')
        s+=f'<details{" open" if ref=="vanilla" else ""}><summary>Hard vs {ref} ({d.mean():+.5f})</summary><p>{wins} improved · {960-wins-losses} tied · {losses} declined</p>'
        s+=f'<p>Across 2,000 paired resamples of the questions, the middle 95% of mean changes ranged from {lo:+.5f} to {hi:+.5f}. {verdict} This measures variation across questions at a single training seed.</p>'
        for i,label in [(d.argmax(),'Largest gain'),(d.argmin(),'Largest loss')]:
            if abs(d[i])<=1e-8 or (label=='Largest gain')!=(d[i]>0): continue
            q=html.escape(baseline[ids[i]]['question'])
            s+=f'<p><b>{label}</b> · <span lang="id">{q}</span><br>{ref.title()} {scores[ref][i]:.3f} → Hard {scores["hard"][i]:.3f}</p>'
        s+='</details>'
    s+='<p><a href="/results/contrastive.csv" download>Download the 960 paired scores (.csv) ↓</a></p>'
    page=site/'studies/arsip/index.html'
    content,n=re.subn(r'(<div id="training-results"[^>]*>).*?</div>\s*(?=<a href="https://www.kaggle.com/code/aldofhrzy/arsip-indonesian-search-on-miracl/versions/11")',lambda m:m[1]+s+'</div>',page.read_text(),flags=re.S)
    assert n==1
    page.write_text(content)
    with (results/'contrastive.csv').open('w') as f:
        writer=csv.writer(f)
        writer.writerow(['case',*scores])
        writer.writerows(zip(ids,*scores.values()))
    print(means)

if __name__=='__main__':
    if '--publish' in sys.argv: publish(Path('site'))
    else: stage()
