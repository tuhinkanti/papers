"""Fixed-packet analysis. No reads of historical responses or grades."""
from collections import Counter,defaultdict
from statistics import mean
import random, math

BASE={'original':dict(low=1.6005733397037744,high=10.3266457671492,gain=8.726072427445425),
      'replication':dict(low=8.435062284947868,high=10.404867841709947,gain=1.9698055567620786)}
ARMS=['L1','L2','H1','H2']
PAIRS=['H1-L1','H1-L2','H2-L1','H2-L2']
def compute(C,R,G,A,seed):
    def hits(c,g):
        return {(v['ref_idx'],v['finding_idx']) for v in g['pairs'] if C[c[0]]['refs'][v['ref_idx']]['label']==1}
    audit={'sample':len(A),'exact_positive_pairs':sum(a['status']==G[c]['status']=='OK' and hits(c,a)==hits(c,G[c]) for c,a in A.items()),
           'unresolved_astra':sum(a['status']=='UNRESOLVED' for a in A.values()),
           'unresolved_glm_in_sample':sum(G[c]['status']=='UNRESOLVED' for c in A)}
    results={'audit':audit,'units':'percentage points unless noted','bootstrap':{'seed':seed,'samples':10000,'clusters':43}}
    data={}
    for i,p in C.items():
        n=sum(r['label']==1 for r in p['refs'])
        sets={a:{k for k,j in hits((i,a),G[i,a])} for a in ARMS}
        d={a:100*len(sets[a])/n for a in ARMS}
        for s in 'LH':
            a,b=s+'1',s+'2'
            d[s]=(d[a]+d[b])/2
            d[b+'-'+a]=x=d[b]-d[a]
            d[s+'_MAD']=abs(x)
            d[s+'_half_MSD']=x*x/2
            d[s+'_changed_recall_pct']=100*int(x!=0)
            d[s+'_changed_hits_pct']=100*int(sets[a]!=sets[b])
        d['gain']=d['H']-d['L']
        for t in PAIRS:d[t]=d[t[:2]]-d[t[3:]]
        if abs(mean(d[t] for t in PAIRS)-d['gain'])>1e-8:raise RuntimeError('pairing inconsistency')
        data[i]=dict(group=p['group'],repo=p['repo'],n=n,metrics=d,valid=all(G[i,a]['status']=='OK' for a in ARMS),
                     resolved=all(G[i,a]['status']!='UNRESOLVED' for a in ARMS))
    repos=sorted({v['repo'] for v in C.values()})
    if len(repos)!=43:raise ValueError('repository count')
    keys=list(next(iter(data.values()))['metrics'])
    clusters={}
    for g,b in BASE.items():
        ids=[i for i,p in C.items() if p['group']==g]
        out=results[g]={'n':len(ids),'historical':b,'arms':{}}
        for a in ARMS:
            rr=[R[i,a] for i in ids]
            cost=sum((r['input_tokens']*.10+r['output_tokens']*.50)/1e6 for r in rr)
            h=sum(len(hits((i,a),G[i,a])) for i in ids)
            out['arms'][a]={'delivery':dict(Counter(r['status'] for r in rr)),'grades':dict(Counter(G[i,a]['status'] for i in ids)),
              'comment_count':dict(Counter(str(len(r['findings'])) if r['findings'] is not None else 'invalid' for r in rr)),
              'slot_utilization_pct':50*mean(len(r['findings'] or []) for r in rr),'matches':h,'estimated_known_usd':cost,
              'usd_per_match':cost/h if h else None,'missing_usage':sum(r['missing_usage'] for r in rr)}
        for flag in ['valid','resolved']:
            z=[data[i]['metrics']['gain'] for i in ids if data[i][flag]]
            out[flag]={'n':len(z),'gain':mean(z) if z else None}
        clusters[g]=[]
        for repo in repos:
            ds=[data[i]['metrics'] for i in ids if C[i]['repo']==repo]
            clusters[g].append((len(ds),[sum(d[k] for d in ds) for k in keys]))
    def draw(group,counts):
        w=[(counts[j],n,vec) for j,(n,vec) in enumerate(clusters[group]) if counts[j] and n]
        denom=sum(k*n for k,n,_ in w)
        if not denom:return None
        z=[sum(k*v[j] for k,_,v in w)/denom for j in range(len(keys))]
        return [math.sqrt(x) if k.endswith('half_MSD') else x for x,k in zip(z,keys)]
    def both(counts):
        o,r=[draw(g,counts) for g in BASE]
        if not o or not r:return None
        return dict(original=o,replication=r,gap=[u-v for u,v in zip(o,r)])
    centers=both([1]*43);results['gap']={}
    rng=random.Random(seed)
    samples={g:[[] for _ in keys] for g in centers}
    for _ in range(10000):
        z=None
        while z is None:z=both(Counter(rng.choices(range(43),k=43)))
        for g,vec in z.items():
            for lst,x in zip(samples[g],vec):lst.append(x)
    for g,v in centers.items():
        out=results[g];m=out['metrics']={}
        for k,center,dist in zip(keys,v,samples[g]):
            dist.sort()
            m[k.replace('half_MSD','noise_sd')]={'mean':center,'ci95':[dist[249],dist[9749]]}
        gains=[m[k]['mean'] for k in PAIRS]
        out['pairing_range']=[min(gains),max(gains)]
        if g in BASE:
            out['positive_pairings']=sum(x>0 for x in gains)
            out['pairings_ge_5']=sum(x>=5 for x in gains)
            out['difference_from_history']={a:m[a]['mean']-BASE[g][k] for a,k in [('L','low'),('H','high'),('gain','gain')]}
            out['draw_differences_from_history']={a:m[a]['mean']-BASE[g]['low' if a[0]=='L' else 'high'] for a in ARMS}
    return results,data

def report(results):
    txt=['# Paper 1 | Study B repeatability results','',
         'Fixed packets and new draws. The gap is original minus follow-up. All intervals use 10,000 joint repository draws. No historical verdict changes.','',
         '| Measure in percentage points | Original 23 | Follow-up 75 | Gap |','|---|---:|---:|---:|']
    for k in ['gain','L','H',*ARMS,*PAIRS,'L2-L1','H2-H1','L_MAD','H_MAD','L_noise_sd','H_noise_sd','L_changed_recall_pct','H_changed_recall_pct','L_changed_hits_pct','H_changed_hits_pct']:
        cells=[]
        for g in ['original','replication','gap']:
            v=results[g]['metrics'][k];lo,hi=v['ci95']
            cells.append(f"{v['mean']:.2f} [{lo:.2f}, {hi:.2f}]")
        txt.append('| '+k+' | '+' | '.join(cells)+' |')
    txt.extend(['','MAD is mean absolute draw difference. Noise SD is the square root of half the mean squared draw difference. Changed recall and changed reference sets are percentages of PRs.'])
    for g in BASE:
        o=results[g];b=o['historical'];q=o['difference_from_history']
        txt.extend(['',f'## {g.capitalize()} sample','',
        f"Historical gain {b['gain']:+.2f} points. New gain minus historical gain {q['gain']:+.2f}. Low and high means shifted {q['L']:+.2f} and {q['H']:+.2f} points. Of four dependent pairings, {o['positive_pairings']} were positive and {o['pairings_ge_5']} reached five points.",
        '',f"Complete quadruples {o['valid']['n']}. Resolved quadruples {o['resolved']['n']}. See RESULTS.json for sensitivity estimates, usage and failures."])
    a=results['audit']
    txt.extend(['','## Agreement','',f"Exact positive pair agreement in {a['exact_positive_pairs']} of {a['sample']} sampled reviews. Astra unresolved {a['unresolved_astra']}, GLM unresolved in the sample {a['unresolved_glm_in_sample']}.",
        '','The same inputs were reused. Sampling and model or grader drift can affect repeatability. These comparisons cannot establish generalization to new PRs.',''])
    return '\n'.join(txt)
