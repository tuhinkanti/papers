"""Checkpoint the frozen participant matrix. Never resubmit an ambiguous attempt."""
import collections
import concurrent.futures
import fcntl
import json
import os
import subprocess
import tempfile
import threading
import time
from freeze import ROOT, MODELS, digest, read, runner
from tracecr_bench import transport

LOCK=read(ROOT/'lock.json')
client=transport._load_siwc_client()
client.MODELS=tuple(dict.fromkeys((*client.MODELS,'gpt-6-luna')))
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as f:
        json.dump(obj,f,indent=1);f.flush();os.fsync(f.fileno())
    os.replace(f.name,path)
def folder(row):
    return ROOT/'cells'/row['pr'].replace('#','__')/row['model']/row['context']/row['effort']/str(row['rep'])
def agy(path,row,prompt):
    model=row['model']+'-'+row['effort']
    with tempfile.TemporaryDirectory(prefix='tracecr-clean-') as cwd:
        cmd=['agy','--model',model,'--effort',row['effort'],'--mode','plan','--sandbox','--disable-slash-commands','--output-format','stream-json','--print-timeout','300s','-p',prompt]
        out=subprocess.run(cmd,cwd=cwd,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=335)
    (path/'stream.jsonl').write_text(out.stdout);(path/'stderr.txt').write_text(out.stderr)
    events=[]
    for line in out.stdout.splitlines():
        try:events.append(json.loads(line))
        except ValueError:continue
    init=next((e['init'] for e in events if e.get('event')=='init'),{})
    res=next((e['result'] for e in events if e.get('event')=='result'),{})
    steps={e['step_update'].get('step_type') for e in events if 'step_update' in e}
    use=res.get('usage') or {};status='DELIVERED'
    if out.returncode or res.get('status')!='SUCCESS':status='PROVIDER_ERROR'
    elif init.get('model')!=model:status='MODEL_IDENTITY_FAILURE'
    elif res.get('num_turns')!=1 or steps-{'user_input','agent_response'}:status='TOOL_CONTRACT_FAILURE'
    return {'status':status,'reported_model':init.get('model'),'steps':sorted(steps),'num_turns':res.get('num_turns'),'advertised_tools':len(init.get('tools',[])), 'text':res.get('response',''),'input_tokens':use.get('input_tokens'),'reasoning_tokens':use.get('thinking_tokens'),'output_tokens':use.get('output_tokens'),'usage_raw':use,'reason':str(res.get('error') or out.stderr[-500:]) if status!='DELIVERED' else None}
def run_lane(m):
    failures=0
    for r in LOCK['schedule']:
        if r['model']!=m:continue
        p=folder(r);p.mkdir(parents=True,exist_ok=True)
        if (p/'record.json').exists():continue
        if (p/'start.json').exists():raise RuntimeError('Ambiguous prior dispatch at '+str(p))
        data=(ROOT/'packets'/r['pr'].replace('#','__')/(r['context']+'.txt')).read_bytes()
        sha=digest(data)
        if sha!=LOCK['packets'][r['pr']]['sha256'][r['context']]:raise ValueError('Packet digest mismatch')
        t=time.time();save(p/'start.json',{'cell':r,'packet_sha256':sha,'started':t})
        try:
            if m.startswith('gemini-'):
                res=agy(p,r,LOCK['review_prompt']+'\n\n'+data.decode())
            else:
                res=transport.call_gpt_sol(p,m,LOCK['review_prompt'],data.decode(),effort=r['effort'],max_output_tokens=LOCK['sol_luna_output_cap'])
            findings,err=runner.parse_findings_json(res.get('text','')) if res['status']=='DELIVERED' else (None,None)
            record={**r,**res,'model':m,'status':'SCHEMA_FAILURE' if err else res['status'],'findings':findings,'parse_error':err,'wall_seconds':time.time()-t,'packet_sha256':sha}
        except Exception as exc:
            record={**r,'status':'TRANSPORT_EXCEPTION','reason':str(exc)[:900],'findings':None,'wall_seconds':time.time()-t,'packet_sha256':sha}
        save(p/'record.json',record)
        print(m,r['pr'],r['context'],r['effort'],r['rep'],record['status'],flush=True)
        reason=str(record.get('reason','')).lower()
        failures=failures+1 if record['status'] in {'PROVIDER_ERROR','TRANSPORT_EXCEPTION','BLOCKED'} else 0
        if any(k in reason for k in ['quota','usage_limit','rate limit','resource_exhausted']) or failures>=3:
            print('LANE PAUSED',m,reason[:300],flush=True);return
def main():
    with (ROOT/'active.lock').open('a') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=[pool.submit(run_lane,m) for m in MODELS]
            for f in concurrent.futures.as_completed(results):f.result()
if __name__=='__main__':main()
