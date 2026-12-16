from pathlib import Path
import concurrent.futures, json, sys, subprocess, hashlib
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
BENCH=Path('<WORKSPACE_ROOT>/tracecr_bench')
sys.path.insert(0,str(BENCH.parent))
from tracecr_bench import packer
def load(p):return json.loads(p.read_text())
def sha(x):return hashlib.sha256(x).hexdigest()
def freeze(p,x):
    if p.exists():assert p.read_bytes()==x,p
    else:p.write_bytes(x)
def main():
    src=BENCH/'data/manifests'
    prior={p['instance_id'] for p in load(src/'first_study_defect_20.json')['prs']+load(ROOT.parent/'TraceCR-heldout/cohort.json')}
    prs=[p for p in load(src/'core_defect_60.json')['prs'] if p['instance_id'] not in prior]
    assert len(prs)==24
    freeze(ROOT/'cohort.json',json.dumps(prs,sort_keys=True).encode())
    packer.ROOT=ROOT
    packer.REPOS_DIR=ROOT/'repos';packer.PACKS_DIR=ROOT/'packs'
    byrepo=defaultdict(list)
    for p in prs:byrepo[p['repo']].append(p)
    def retrieve(group):
        for p in group:
            slug=p['instance_id'].replace('#','__')
            dest=ROOT/'packets'/slug;dest.mkdir(parents=True,exist_ok=True)
            if (dest/'packet.txt').exists():continue
            p['github']={'pr_merge_commit_sha':subprocess.check_output(['gh','api',f"repos/{p['repo']}/pulls/{p['pr_number']}",'--jq','.merge_commit_sha'],text=True).strip()}
            packer.build_packs_for_pr(p)
            raw=packer.PACKS_DIR/slug
            diff=(raw/'diff_only.txt').read_bytes()
            ctx=(raw/'repo_context.txt').read_bytes()
            assert ctx.startswith(diff)
            extra=ctx[len(diff):].decode()
            freeze(dest/'packet.txt',diff+extra[:18000].encode())
            print('prepared',slug,flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(retrieve,byrepo.values()))
    print('ready',len(prs))
if __name__=='__main__':main()
