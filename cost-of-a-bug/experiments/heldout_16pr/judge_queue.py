"""Resume explicitly quota-rejected judge jobs after the advertised local reset."""
import datetime as dt
import fcntl
import re
import time
from zoneinfo import ZoneInfo
from grade import ROOT,main as grade,read

def next_reset(message, observed=None):
    match=re.search(r'resets?\s+(?:at\s+)?(\d{1,2})(?::(\d\d))?\s*(am|pm)',message,re.I)
    if not match:return None
    zone=ZoneInfo('America/Los_Angeles')
    now=dt.datetime.fromtimestamp(observed,zone) if observed else dt.datetime.now(zone)
    hour=int(match[1])%12+(12 if match[3].lower()=='pm' else 0)
    target=now.replace(hour=hour,minute=int(match[2] or 0),second=30,microsecond=0)
    return (target if target>now else target+dt.timedelta(days=1)).timestamp()

def main():
    while True:
        rejected=[]
        for p in (ROOT/'cells').glob('*/*/*/*/*/grade/matches.json'):
            receipt=p.parent/'result.json'
            if not receipt.exists():continue
            result=read(receipt)
            if result.get('status')!='PROVIDER_ERROR':continue
            message=str(result.get('reason','')).lower()
            if 'limit' in message and 'reset' in message:
                rejected.append((p.parent,message))
        if rejected:
            targets=[]
            for path,message in rejected:
                marker=path/'reset_at'
                if not marker.exists():
                    stamp=next_reset(message,(path/"result.json").stat().st_mtime)
                    if stamp is None:raise RuntimeError('Unrecognized reset time: '+message)
                    marker.write_text(str(stamp))
                targets.append(float(marker.read_text()))
            wake=max(targets)
            print('Judge queue resumes',dt.datetime.fromtimestamp(wake).isoformat(),flush=True)
            while time.time()<wake:time.sleep(min(55,wake-time.time()))
            for path,_ in rejected:
                # Preserve all earlier receipts at a sibling path before the new dispatch.
                path.rename(path.with_name(f'judge_quota_{time.time_ns()}'))
        grade()
        if not any('reset' in str(read(p).get('reason','')).lower() for p in (ROOT/'cells').glob('*/*/*/*/*/grade/matches.json')):
            return
if __name__=='__main__':main()
