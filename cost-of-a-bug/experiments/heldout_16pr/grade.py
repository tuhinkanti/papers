"""Grade each delivered review in a blind nonparticipant session; preserve failures."""
import concurrent.futures
import fcntl
import json
import time
from run import LOCK,ROOT,folder,read,save
from freeze import scorer
from tracecr_bench import transport

PRS={p['instance_id']:p for p in read(ROOT/'cohort.json')}
def grade(r):
    base=folder(r)
    out=base/'grade'
    record=read(base/'record.json'); findings=record.get('findings')
    if record['status']!='DELIVERED':return
    out.mkdir(exist_ok=True)
    if (out/'matches.json').exists():return
    if not findings:
        save(out/'matches.json',{'status':'OK','matches':[],'note':'empty review'});return
    refs=PRS[r['pr']]['reference_comments']
    prompt=scorer.build_judge_prompt(r['pr'],refs,findings)
    if (out/'started.json').exists():
        if not (out/'result.json').exists():raise ValueError('Ambiguous judge dispatch '+str(base))
        result=read(out/'result.json')
    else:
        save(out/'started.json',{'started':time.time()})
        result=transport.call_claude_isolated_cli(out,LOCK['judge_model'],LOCK['judge_prompt'],prompt,effort=LOCK['judge_effort'])
    matched=[]
    try:
        if result['status']!='DELIVERED':raise ValueError(result.get('reason') or result['status'])
        matched=scorer.parse_judge_matches(result['text'])
        fi=[m['finding_idx'] for m in matched];ri=[m['ref_idx'] for m in matched]
        if len(set(fi))!=len(fi) or len(set(ri))!=len(ri) or any(i<0 or i>=len(findings) for i in fi) or any(i<0 or i>=len(refs) for i in ri):
            raise ValueError('Invalid or duplicated reference/finding index')
        save(out/'matches.json',{'status':'OK','matches':matched})
    except ValueError as exc:
        save(out/'matches.json',{'status':'UNRESOLVED','reason':str(exc)[:500]})
    return result['status']
def main():
    with (ROOT/'grade.lock').open('a') as h:
        fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            ready=[r for r in LOCK['schedule'] if (folder(r)/'record.json').exists()]
            todo=[r for r in ready if read(folder(r)/'record.json')['status']=='DELIVERED' and not (folder(r)/'grade/matches.json').exists()]
            if todo:
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                    outcomes=list(pool.map(grade,todo[:2]))
                if any(x in ('PROVIDER_ERROR','TIMEOUT') for x in outcomes):
                    print('Judge paused on provider failure',flush=True);break
                continue
            if len(ready)==len(LOCK['schedule']):break
            with (ROOT/'active.lock').open('a') as participant:
                try:fcntl.flock(participant,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:pass
                else:break
            time.sleep(8)
if __name__=='__main__':main()
