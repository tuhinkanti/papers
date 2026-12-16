"""Summarize fixed-comment strategies once the frozen assignments are terminal."""
import itertools
import random
import sys
import time
from statistics import mean
from experiment import ROOT,MODELS,PRS,rootcell,load,save
from analysis import intervals
sys.path.insert(0,str(ROOT.parent/'TraceCR-effort-value'))
from value import price
ARMS=('one_low','one_high','two_low')

def analyze():
    plan=load(ROOT/'lock.json')
    prs=plan['prs']; repos={pr:PRS[pr]['repo'] for pr in prs}
    graded=sum((rootcell(pr,m)/'grades'/arm/'grade.json').is_file() for pr,m,arm in itertools.product(prs,MODELS,ARMS))
    reviews=sum((rootcell(pr,m)/kind/'result.json').is_file() for pr,m,kind in itertools.product(prs,MODELS,('low1','low2','high')))
    total=len(prs)*len(MODELS)*3
    progress=f'{reviews}/{total} reviewer receipts; {graded}/{total} final strategy records.'
    save(ROOT/'progress.json',{'reviewer_receipts':reviews,'strategy_records':graded,'planned_each':total})
    lines=['# Fixed two-comment review experiment','',progress,'','Participants: GPT-6.2 Sol, GPT-6 Luna and Claude Sonnet 5.5. GLM-5.3 is the blind reference-matching judge. [Frozen protocol and packet hashes](lock.json).']
    if graded!=total:
        (ROOT/'STATUS.md').write_text('\n'.join(lines)+'\n')
        return False
    out={};disagreements=[]
    for m in MODELS:
        metrics={}
        for pr in prs:
            cell=rootcell(pr,m); outputs=load(cell/'outputs.json')
            refs=PRS[pr]['reference_comments'];den=sum(r['label']==1 for r in refs);metrics[pr]={}
            for arm,passes in [('one_low',['low1']),('one_high',['high']),('two_low',['low1','low2','selector'])]:
                fs=outputs[arm];g=load(cell/'grades'/arm/'grade.json')
                positive={p['ref_idx'] for p in g['pairs'] if refs[p['ref_idx']]['label']==1}
                receipts=[cell/k/'result.json' for k in passes if (cell/k/'result.json').exists()]
                costs=[price(p,load(p)) for p in receipts]
                metrics[pr][arm]=dict(status=g['status'],hits=sorted(positive),recall=len(positive)/den,
                    max_recall=min(den,len(fs or []))/den if g['status']=='UNRESOLVED' else len(positive)/den,
                    comments=len(fs or []),cost=sum(costs) if None not in costs else None,
                    seconds=sum(load(p).get('elapsed_seconds',0) or 0 for p in receipts))
            if all(metrics[pr][a]['status']=='OK' for a in ARMS):
                hitsets={a:set(metrics[pr][a]['hits']) for a in ARMS}
                for a in ARMS:
                    unique=hitsets[a]-set.union(*(hitsets[b] for b in ARMS if b!=a))
                    for ix in unique:
                        g=load(cell/'grades'/a/'grade.json')
                        fi=next(p['finding_idx'] for p in g['pairs'] if p['ref_idx']==ix)
                        disagreements.append({'pr':pr,'snapshot':f"https://github.com/{PRS[pr]['repo']}/tree/{PRS[pr]['target_commit']}",'finding':outputs[a][fi]})
        summary={}
        for a in ARMS:
            rows=[r[a] for r in metrics.values()]
            priced=[r['cost'] for r in rows if r['cost'] is not None]
            summary[a]={'operational_recall_bounds':[mean(r[k] for r in rows) for k in ('recall','max_recall')],
                        'mean_comments':mean(r['comments'] for r in rows),'mean_usd_priced':mean(priced) if priced else None,'priced_prs':len(priced),
                        'mean_seconds':mean(r['seconds'] for r in rows),'delivered_scored':sum(r['status']=='OK' for r in rows)}
        comparisons={}
        for a,b in [('one_high','one_low'),('two_low','one_low'),('two_low','one_high')]:
            diffs={p:v[a]['recall']-v[b]['recall'] for p,v in metrics.items() if v[a]['status']==v[b]['status']=='OK'}
            comparisons[a+' minus '+b]=intervals(diffs,repos)
        out[m]={'strategies':summary,'paired_contrasts':comparisons,'per_pr':metrics}
    save(ROOT/'results.json',out)
    lines+=['','| Reviewer | Strategy | Operational recall bounds | Mean comments | Mean USD per priced PR | Priced PRs |','|---|---|---:|---:|---:|---:|']
    for m,x in out.items():
        for a,s in x['strategies'].items():
            lo,hi=s['operational_recall_bounds'];cost=s['mean_usd_priced'];amount='unknown' if cost is None else f'{cost:.5f}'
            lines.append(f"| {m} | {a} | {lo:.1%}–{hi:.1%} | {s['mean_comments']:.2f} | {amount} | {s['priced_prs']} |")
    lines+=['','GPT costs use the prior study’s standard API-equivalent rate snapshot. Sonnet costs use CLI-reported USD. Two-pass costs include selection. Operational bounds count unusable deliveries as zero and unresolved matches as unknown. Per-PR paired estimates and repository-bootstrap intervals are in [results.json](results.json).']
    (ROOT/'STATUS.md').write_text('\n'.join(lines)+'\n')
    random.Random(6012).shuffle(disagreements)
    seen=set();sample=[]
    for item in disagreements:
        if item['pr'] not in seen:
            seen.add(item['pr']);sample.append({**item,'validity':'','priority':'','evidence':''})
        if len(sample)==6:break
    save(ROOT/'blinded_disagreements.json',sample)
    return True
if __name__=='__main__':
    while not analyze():time.sleep(30)
