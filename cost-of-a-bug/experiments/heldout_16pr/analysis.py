"""Publish progress and complete-case diagnostics; unlock outcome estimates after collection."""
import collections
import itertools
import random
import statistics
import time
from freeze import ROOT, MODELS, CONTEXTS, EFFORTS, read
from run import folder, save

def intervals(values, repos):
    clusters=collections.defaultdict(list)
    for pr,v in values.items():
        if v is not None:clusters[repos[pr]].append(v)
    if not clusters:return None
    names=sorted(clusters)
    def estimate(draw):
        return sum(sum(clusters[k]) for k in draw)/sum(len(clusters[k]) for k in draw)
    rng=random.Random(40731)
    boots=sorted(estimate(rng.choices(names,k=len(names))) for _ in range(10000))
    return {'mean':estimate(names),'pr_count':sum(map(len,clusters.values())),'repo_count':len(names),
            'ci95':[boots[250],boots[9749]],'ci98_75':[boots[62],boots[9937]],
            'leave_one_repo_out':{k:estimate([n for n in names if n!=k]) for k in names} if len(names)>1 else {}}

def summarize():
    plan=read(ROOT/'lock.json')['schedule']; prs=read(ROOT/'cohort.json')
    ref={p['instance_id']:p['reference_comments'] for p in prs}
    repo={p['instance_id']:p['repo'] for p in prs}
    counts=collections.defaultdict(collections.Counter); cells={}; judges=collections.Counter()
    for r in plan:
        p=folder(r);m=r['model']
        if not (p/'record.json').is_file():
            counts[m]['started_without_record' if (p/'start.json').exists() else 'not_started']+=1;continue
        row=read(p/'record.json');counts[m][row['status']]+=1
        matches=None
        if row['status']=='DELIVERED':
            grade=p/'grade/matches.json'
            if grade.exists():
                g=read(grade);state=g['status'];judges[state]+=1
                if state=='OK':
                    matches={j['ref_idx'] for j in g['matches'] if ref[r['pr']][j['ref_idx']]['label']==1}
            else:judges['pending']+=1
        else:matches=set()
        cells[(m,r['pr'],r['context'],r['effort'],r['rep'])]=(row,matches)
    report={'scheduled':len(plan),'participant_terminal':len(cells),'model_status':dict(counts),'judge_status':dict(judges)}
    save(ROOT/'status.json',report)
    if len(cells)!=len(plan) or judges['pending']:return
    out={}
    for m in MODELS:
        arms={};bypr={};bounds={};recall={};change={};tokens={};balanced={}
        for pr in ref:
            total=sum(x['label']==1 for x in ref[pr]); lo={};hi={};input_ok=[]
            for ctx,effort in itertools.product(CONTEXTS,EFFORTS):
                pair=[cells[m,pr,ctx,effort,rep] for rep in (1,2)]
                hits=[len(x)/total if x is not None else None for _,x in pair]
                lo[ctx,effort]=sum(0 if x is None else x for x in hits)/2
                hi[ctx,effort]=sum(1 if x is None else x for x in hits)/2
                recall.setdefault((ctx,effort),{})[pr]=lo[ctx,effort] if all(x is not None for x in hits) else None
            for ctx in CONTEXTS:
                changes=[]
                for rep in (1,2):
                    a,b=(cells[m,pr,ctx,e,rep] for e in EFFORTS)
                    if any(row['status']!='DELIVERED' or h is None for row,h in (a,b)):continue
                    changes.append({name:[{'ref_idx':i,'class':ref[pr][i]['context']} for i in sorted(ids)]
                                    for name,ids in [('high_only',b[1]-a[1]),('low_only',a[1]-b[1]),('shared',a[1]&b[1])]})
                change[pr+'|'+ctx]=changes
            plus=[('relevant','high'),('control','low')];minus=[('control','high'),('relevant','low')]
            lower=sum(lo[k] for k in plus)-sum(hi[k] for k in minus)
            upper=sum(hi[k] for k in plus)-sum(lo[k] for k in minus)
            bounds[pr]=[lower,upper];bypr[pr]=lower if abs(upper-lower)<1e-12 else None
            vals=[]
            for rep in (1,2):
                a,b,d=(cells[m,pr,ctx,'high',rep][0] for ctx in ('relevant','control','diff'))
                if all(row['status']=='DELIVERED' and row.get('reasoning_tokens') is not None for row in (a,b)):
                    vals.append(a['reasoning_tokens']-b['reasoning_tokens'])
                if all(row['status']=='DELIVERED' and row.get('input_tokens') is not None for row in (a,b,d)):
                    added=a['input_tokens']-d['input_tokens']
                    input_ok.append(added>0 and abs(a['input_tokens']-b['input_tokens'])<=0.02*added)
            tokens[pr]=statistics.mean(vals) if vals else None
            if len(input_ok)==2 and all(input_ok):balanced[pr]=bypr[pr]
        for arm,vals in recall.items():arms['|'.join(arm)]=intervals(vals,repo)
        micro={}
        delivered_effort={}
        for ctx in CONTEXTS:
            diffs={}
            for pr in ref:
                denom=sum(x["label"]==1 for x in ref[pr]);paired=change[pr+"|"+ctx]
                diffs[pr]=statistics.mean((len(v["high_only"])-len(v["low_only"]))/denom for v in paired) if paired else None
            delivered_effort[ctx]=intervals(diffs,repo)
        for ctx,effort in itertools.product(CONTEXTS,EFFORTS):
            rows=[(pr, cells[m,pr,ctx,effort,i]) for pr in ref for i in (1,2)]
            available=[(pr,h) for pr,(r,h) in rows if h is not None]
            den=sum(sum(x['label']==1 for x in ref[pr]) for pr,h in available)
            delivered=[(pr,h) for pr,(r,h) in rows if h is not None and r['status']=='DELIVERED']
            micro[ctx+'|'+effort]={'available_micro_recall':sum(len(h) for _,h in available)/den if den else None,
                                  'delivered_scored':len(delivered),'scheduled':len(rows),
                                  'mean_delivered_wall_seconds':statistics.mean(r['wall_seconds'] for _,(r,_) in rows if r['status']=='DELIVERED') if any(r['status']=='DELIVERED' for _,(r,_) in rows) else None}
            costs=[r.get('cost_usd_reported') for _,(r,_) in rows]
            micro[ctx+'|'+effort]['cells_with_reported_usd']=sum(x is not None for x in costs)
            micro[ctx+'|'+effort]['usd_per_scheduled_review']=statistics.mean(costs) if all(x is not None for x in costs) else None
            delivered_costs=[r.get('cost_usd_reported') for _,(r,_) in rows if r['status']=='DELIVERED']
            micro[ctx+'|'+effort]['usd_per_delivered_review']=statistics.mean(delivered_costs) if delivered_costs and all(x is not None for x in delivered_costs) else None
        out[m]={'complete_judgment_interaction':intervals(bypr,repo),'unresolved_measurement_interaction_bounds':[statistics.mean(v[i] for v in bounds.values()) for i in (0,1)],
                'operational_arm_means_available':arms,'paired_high_effort_reasoning_tokens':intervals(tokens,repo),
                'input_length_balanced_interaction':intervals(balanced,repo),'micro':micro,'delivered_paired_effort_delta':delivered_effort,'delivered_pairs_catches':change}
    save(ROOT/'results.json',out)
if __name__=='__main__':summarize()
