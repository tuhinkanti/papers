"""Restart pending lanes after an explicit provider cooldown; never duplicate a review."""
import fcntl
import subprocess
import sys
import time
from pathlib import Path
from freeze import ROOT, read
from judge_queue import next_reset
from run import LOCK, folder, save

def alive(name):
    with (ROOT/name).open('a') as f:
        try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return True
        return False

def launch(script,log):
    with (ROOT/log).open('a') as f:
        return subprocess.Popen([sys.executable,str(ROOT/script)],cwd=ROOT,stdout=f,stderr=f)

def run():
    jobs={}
    while True:
        records=[folder(r)/'record.json' for r in LOCK['schedule']]
        missing=[p for p in records if not p.exists()]
        if missing and not alive('active.lock') and ('participants' not in jobs or jobs['participants'].poll() is not None):
            ambiguous=[p for p in missing if p.with_name('start.json').exists()]
            if ambiguous:
                save(ROOT/'supervisor-block.json',{'reason':'Unresolved prior dispatch','cell':str(ambiguous[0].parent)});return
            recent=sorted((p for p in records if p.exists()),key=lambda p:p.stat().st_mtime,reverse=True)
            cooldown=0
            for model in {r['model'] for r in LOCK['schedule'] if not (folder(r)/'record.json').exists()}:
                paths=[p for p in recent if p.parents[3].name==model]
                if not paths:continue
                row=read(paths[0]);reason=str(row.get('reason','')).lower()
                if any(x in reason for x in ('quota','limit','exhausted')):
                    stamp=next_reset(reason,paths[0].stat().st_mtime) or paths[0].stat().st_mtime+3600
                    cooldown=max(cooldown,stamp)
                elif len(paths)>=3 and all(read(p)['status'] in {'TRANSPORT_EXCEPTION','PROVIDER_ERROR','BLOCKED'} for p in paths[:3]):
                    save(ROOT/'supervisor-block.json',{'reason':'Repeated provider/transport errors without a quota reset','model':model,'detail':reason});return
            if time.time()>=cooldown:jobs['participants']=launch('run.py','participant.log')
        if not missing:
            grades_pending=any(read(p)['status']=='DELIVERED' and not (p.parent/'grade/matches.json').exists() for p in records)
            if not grades_pending:return
            if not alive('grade.lock') and ('judge' not in jobs or jobs['judge'].poll() is not None):
                quota=any((p.parent/'grade/reset_at').exists() for p in records)
                if not quota:jobs['judge']=launch('judge_queue.py','judge.log')
        time.sleep(50)
if __name__=='__main__':run()
