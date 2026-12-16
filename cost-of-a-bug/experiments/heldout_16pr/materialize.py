import concurrent.futures
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
root=Path(__file__).resolve().parent
bench=Path('<WORKSPACE_ROOT>/tracecr_bench')
sys.path.insert(0,str(bench.parent))
from tracecr_bench import packer
packer.ROOT=root
packer.REPOS_DIR=root/'data/repos'
packer.PACKS_DIR=root/'data/packs'
packer.REPOS_DIR.mkdir(parents=True,exist_ok=True)
def read(name):
    return json.loads((bench/'data/manifests'/name).read_text())['prs']
old={x['repo'] for x in read('first_study_defect_20.json')}
prs=[x for x in read('core_defect_60.json') if x['repo'] not in old]
assert len(prs)==16
(root/'cohort.json').write_text(json.dumps(prs,sort_keys=True,indent=1))
groups=defaultdict(list)
for pr in prs: groups[pr['repo']].append(pr)
def get(group):
    for pr in group:
        ident=pr['instance_id']
        meta=packer.PACKS_DIR/ident.replace('#','__')/'pack_meta.json'
        if meta.is_file():continue
        merge=subprocess.check_output(['gh','api',f"repos/{pr['repo']}/pulls/{pr['pr_number']}",'--jq','.merge_commit_sha'],text=True).strip()
        pr['github']={'pr_merge_commit_sha':merge}
        packer.build_packs_for_pr(pr)
        print('ready',ident,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    futures=[pool.submit(get,v) for v in groups.values()]
    for fut in concurrent.futures.as_completed(futures):
        fut.result()
