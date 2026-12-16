"""Refresh status and materialize the locked analysis once the last judge terminates."""
import time
from analysis import summarize
from freeze import ROOT,read
if __name__=='__main__':
    while True:
        summarize()
        if (ROOT/'results.json').exists():
            print('Analysis completed',flush=True);break
        time.sleep(45)
