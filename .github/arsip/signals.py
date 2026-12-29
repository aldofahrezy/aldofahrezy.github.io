"""Publish verified numeric Arsip outputs into the existing comparison panel."""
import csv, html, io, math, os, re, sys
from pathlib import Path
from fetch import fetch, download

def publish(body,site):
    import numpy as np
    results=site/'results'
    def read(name):
        with (results/name).open() as f:
            return list(csv.DictReader(f))
    old={int(r['case']):r for r in read('adaptive_fusion.csv')}
    questions={int(r['case']):r['question'] for r in read('arsip_audit.csv')}
    grid={(int(r['case']),float(r['bm25_weight'])):float(r['ndcg']) for r in read('fusion_weights.csv')}
    fields='case fold fixed question question_weight disagreement movement different_first bm_margin bge_margin ranks_weight ranks margins_weight margins combined_weight combined'.split()
    table=csv.DictReader(io.StringIO(body.decode()))
    assert table.fieldnames==fields
    rows=[{k:float(r[k]) for k in fields} for r in table]
    assert len(rows)==len(old)==960 and {r['case'] for r in rows}==set(old)
    assert len(grid)==6720
    for r in rows:
        k=r['case']
        assert r['fold']==int(old[k]['fold'])
        assert r['question_weight']==float(old[k]['bm25'])
        assert all(-1e-9<=r[x]<=1+1e-9 for x in fields[5:10])
        assert r['different_first'] in (0,1)
        for key in ('fixed','question','ranks','margins','combined'):
            w=.25 if key=='fixed' else r[key+'_weight']
            assert abs(r[key]-grid[k,w])<1e-8
    labels={'fixed':'Fixed 25/75','question':'Question only','ranks':'+ disagreement','margins':'+ margins','combined':'+ both'}
    scores={k:np.array([r[k] for r in rows]) for k in labels}
    means={k:v.mean() for k,v in scores.items()}
    start=math.floor(min(means.values())*1000)/1000-.001
    end=math.ceil(max(means.values())*1000)/1000+.001
    s=f'<h3>Mean nDCG@10 across 960 questions</h3><p>The scale runs from {start:.3f} to {end:.3f} so small differences are visible. Each of the last three rows adds clues to the question-only model.</p><div>'
    for key,label in labels.items():
        width=100*(means[key]-start)/(end-start)
        s+=f'<div class="scoreline">{label}<span><i style="width:{width:.3f}%"></i></span><b>{means[key]:.5f}</b></div>'
    s+='</div><p>Open either comparison to see the biggest gain and loss. The intervals cover the middle 95% of 2,000 paired resamples of these predictions. The original fixed mix was chosen on this set, so the comparison remains exploratory.</p>'
    for key,label in [('fixed','25/75'),('question','question only')]:
        d=scores['combined']-scores[key]
        lo,hi=np.quantile(np.random.default_rng(42).choice(d,(2000,len(d))).mean(axis=1),[.025,.975])
        wins=int(sum(d>1e-8))
        lost=int(sum(d< -1e-8))
        finding='The interval includes zero, so the direction remains uncertain.' if lo<=0<=hi else 'The interval stays above zero.' if lo>0 else 'The interval stays below zero.'
        s+=f'<details{" open" if key=="fixed" else ""}><summary>Both signals vs {label} ({d.mean():+.5f})</summary><p>{wins} improved · {960-wins-lost} tied · {lost} declined</p><p>The average change ranged from {lo:+.5f} to {hi:+.5f} in the central 95% of resamples. {finding}</p>'
        for i in [d.argmax(),d.argmin()]:
            if abs(d[i])<1e-8: continue
            r=rows[i]
            before=.25 if key=='fixed' else r['question_weight']
            s+=f'<p><b lang="id">{html.escape(questions[r["case"]])}</b><br>BM25’s share went from {before:.0%} to {r["combined_weight"]:.0%}, moving the score from {r[key]:.3f} to {r["combined"]:.3f}. The margins were {r["bm_margin"]:.2f} for BM25 and {r["bge_margin"]:.2f} for BGE-M3, with {r["disagreement"]:.0%} disagreement in the top three.</p>'
        s+='</details>'
    s+='<p><a download href="/results/ranking_signals.csv">Download all 960 predictions (.csv) ↓</a></p>'
    page=site/'studies/arsip/index.html'
    content,n=re.subn(r'(<div id="signal-results"[^>]*>).*?</div>\s*</section>',lambda m:m[1]+s+'</div></section>',page.read_text(),flags=re.S)
    assert n==1
    page.write_text(content)
    with (results/'ranking_signals.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(means)

if __name__=='__main__':
    if '--publish' in sys.argv:
        publish(Path('kaggle.csv').read_bytes(),Path('site'))
        sys.exit()
    data=fetch('arsip-indonesian-search-on-miracl')
    if 'Traceback (most recent call last)' in data.get('log',''):
        raise RuntimeError('Inspect Kaggle log')
    for f in data.get('files',[]):
        if f['fileName']=='ranking_signals.csv':
            Path('kaggle.csv').write_bytes(download(f))
            with open(os.environ['GITHUB_OUTPUT'],'a') as out:
                print('ready=true',file=out)
            break
    else:
        print('Waiting for Kaggle ranking signals')
