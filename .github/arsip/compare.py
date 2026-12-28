"""Run from the site root after downloading *_audit.csv from each Kaggle run."""
from pathlib import Path
import pandas as pd
import numpy as np
import json

def build(key):
    df=pd.read_csv(f'public/results/{key}_audit.csv')
    night=key=='night'
    eye=key=='atlas'
    arsip=key=='arsip'
    assert not df.isna().any().any()
    if arsip:
        counts = df.groupby(['case','model']).size().unstack(fill_value=0)
        assert counts.shape == (960,4) and (counts == 1).all().all()
        assert df.groupby('case')[['words','pool','relevant','question']].nunique().eq(1).all().all()
        lexical = pd.read_csv('public/results/ranking_scores.csv')
        bm25 = lexical[lexical.method == 'BM25'].set_index('query').sort_index()
        dense = df[df.model == 'BM25'].set_index('case').sort_index()
        assert dense.index.equals(bm25.index)
        assert np.allclose(dense.score, bm25.ndcg10)
        assert (dense.pool == bm25.candidates).all()
    if night:
        df['finish']=df.ticks.where(df.score==1)
        df['collision']=df.outcome.eq('collision')
        df['timeout']=df.outcome.eq('timeout')
        # Charge every failed run the full budget to avoid rewarding early crashes.
        df['cost']=df.finish.fillna(3*df.lanes)
    splits=({'All eyes':df} if eye else
            {'All 960 questions':df,'Up to five words':df[df.words<=5],'Six or more words':df[df.words>5]} if arsip else
            {f'{i} lanes{suffix} · {j}':df[(df.lanes==i)&(df.speed==speed)&((df.trial==j) if j!=0 else True)]
             for i,speed,suffix in [(8,1,""),(8,2," · 2×"),(16,1,"")] for j in range(4)})
    metrics=(['score','clDice','thin','miss','extra'] if eye else ['score','miss'] if arsip
             else ['score','finish','collision','timeout','safe_waits','cost'])
    models=list(df.model.unique())
    assert set(models)==set(['Tiny U-Net','Context 3','No skip','Context 7'] if eye else
        ['BM25','BGE 64','BGE 512','Hybrid'] if arsip else ['Tabular','Safe rule','Speed rule','Memory table','Single Q','Double DQN','No memory'])
    assert len(df)==(76 if eye else 3840 if arsip else 63000)
    output=[]
    for label,part in splits.items():
        means=part.groupby('model')[metrics].mean().reindex(models)
        if night:label=label[:-1]+('all seeds' if label.endswith('0') else 'seed '+label[-1])
        comparisons=[]
        focal='Context 7' if eye else 'BGE 512' if arsip else 'Double DQN'
        for other in (['Memory table','Speed rule','Tabular','No memory','Single Q','Safe rule'] if night else models):
            if focal==other:continue
            metric='cost' if night else 'score'
            paired=part.pivot(index=['case','trial'] if night else 'case',columns='model',values=metric)
            assert not paired.isna().any().any()
            gap=(paired[other]-paired[focal]) if night else (paired[focal]-paired[other])
            wins=int((gap>1e-8).sum())
            losses=int((gap< -1e-8).sum())
            # Resample route IDs as clusters so repeated training seeds stay paired.
            units=gap.groupby(level=0).mean()
            ci=np.quantile(np.random.default_rng(42).choice(units,(2000,len(units))).mean(1),[.025,.975])
            examples=[]
            for idx in dict.fromkeys([gap.idxmin(),gap.idxmax()]):
                if abs(gap[idx])<=1e-8:continue
                num=idx[0] if night else idx
                rows=part[part['case']==num].set_index('model')
                if night: rows=rows[rows.trial==idx[1]]
                def describe(m):
                    r=rows.loc[m]
                    if night:return f'{r.outcome} in {r.ticks} ticks, lane {r.last_lane}'
                    if eye:return f'{r.score:.3f} Dice, {r.miss:.1%} missed'
                    return f'{r.score:.3f} nDCG, first passage {r["first"]} ({"irrelevant" if r.miss else "relevant"})'
                title=(f'Route {num} · seed {idx[1]}' if night else f'Eye {num}' if eye else f'Q{num} · {rows.question.iloc[0]}')
                examples.append([title,describe(focal),describe(other)])
            bound=24 if night and part.lanes.iloc[0]==8 else 48 if night else .15 if eye else 1
            values=np.where(abs(gap)<1e-8,0,gap)
            bound=max(bound,float(np.abs(values).max()))
            hist=np.histogram(values,bins=np.linspace(-bound,bound,16))[0].tolist()
            comparisons.append(dict(hist=hist,bound=bound,other=other,counts=[wins,len(gap)-wins-losses,losses],
                                    delta=round(gap.mean(),5),ci=ci.round(5).tolist(),examples=examples))
        output.append(dict(label=label,models=models,focal=focal,means=json.loads(means.to_json(orient='values')),comparisons=comparisons))
    Path(f'src/data/{key}-comparison.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':
    for key in ['arsip','night','atlas']:
        build(key)
