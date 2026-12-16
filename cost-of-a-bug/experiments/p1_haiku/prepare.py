"""Build and hash the P1-Haiku packets. Makes no model call. Resumable: existing packets are reused."""
import collections, hashlib, json, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path.home() / "Library/Caches/p1h-packets"          # third-party code stays outside the study tree
BENCH = HERE.parents[3] / "tracecr_bench"
TOP2 = Path.home() / "Documents/ChatGPT/photos"
sys.path.insert(0, str(BENCH.parent))
from tracecr_bench import packer                                            # noqa: E402
from tracecr_bench.scripts.build_defect_split import summarize_prs          # noqa: E402
packer.ROOT, packer.REPOS_DIR, packer.PACKS_DIR = WORK, WORK / "repos", WORK / "packs"
SEED, N, PER_REPO, EXTRA = "P1H-20261210", 75, 4, 18000
MAX_BYTES = 300_000                                             # about 100K tokens, Haiku's price-tier limit
sha = lambda b: hashlib.sha256(b).hexdigest()


def ids_in(x):
    if isinstance(x, dict):
        if isinstance(x.get("instance_id"), str):
            yield x["instance_id"]
        x = list(x.values())
    if isinstance(x, list):
        for y in x:
            yield from ids_in(y)


def used():
    files = list((BENCH / "data/manifests").glob("*.json")) + list(TOP2.glob("TraceCR*/cohort.json"))
    return {i for f in files for i in ids_in(json.loads(f.read_text()))}


def build(p):
    slug = p["instance_id"].replace("#", "__")
    dest = WORK / "packets" / slug / "packet.txt"
    if dest.exists():
        blob = dest.read_bytes()
        if len(blob) > MAX_BYTES: raise ValueError(f"packet is {len(blob)} bytes, over {MAX_BYTES}")
        return blob
    merge = subprocess.check_output(["gh", "api", f"repos/{p['repo']}/pulls/{p['pr_number']}", "--jq",
                                     ".merge_commit_sha"], text=True, timeout=60).strip()
    q = {**p, "github": {"pr_merge_commit_sha": merge}}       # same metadata the 23-PR builder passed
    packer.build_packs_for_pr(q)
    raw = packer.PACKS_DIR / slug
    diff, ctx = (raw / "diff_only.txt").read_bytes(), (raw / "repo_context.txt").read_bytes()
    assert ctx.startswith(diff)
    blob = diff + ctx[len(diff):].decode()[:EXTRA].encode()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(blob)
    return build(p)                                          # re-read so the size limit applies


def main():
    rows = json.loads((BENCH / "data/cache/aacr_v1.json").read_text())
    prior = used()
    pool = [p for p in summarize_prs(rows) if p["instance_id"] not in prior and p["counts"]["label_1_total"] >= 1]
    pool.sort(key=lambda p: sha(f"{SEED}/{p['instance_id']}".encode()))
    print("eligible", len(pool), flush=True)
    results, locks = {}, collections.defaultdict(threading.Lock)

    def attempt(p):
        with locks[p["repo"]]:                                # a bare repo cache is shared by a repository's PRs
            for _ in range(2):
                try:
                    results[p["instance_id"]] = ("ok", build(p)); break
                except Exception as e:
                    err = (getattr(e, "stderr", "") or str(e))
                    results[p["instance_id"]] = ("skip", re.sub(r"\s+", " ", str(err))[-300:])
        print(p["instance_id"], results[p["instance_id"]][0], flush=True)

    while True:
        chosen, skipped, count, need = [], [], collections.Counter(), []
        for p in pool:
            if len(chosen) + len(need) == N: break
            if count[p["repo"]] == PER_REPO: continue
            r = results.get(p["instance_id"])
            if r and r[0] == "skip":
                skipped.append({"instance_id": p["instance_id"], "reason": r[1]}); continue
            count[p["repo"]] += 1
            (chosen if r else need).append(p)
        if not need: break
        with ThreadPoolExecutor(6) as ex: list(ex.map(attempt, need))
    out = [{k: p[k] for k in ("instance_id", "repo", "language", "pr_number", "base_commit", "target_commit",
                              "pr_change_line_count", "counts", "reference_comments")}
           | {"packet_sha256": sha(results[p["instance_id"]][1]), "packet_bytes": len(results[p["instance_id"]][1])}
           for p in chosen]
    (HERE / "cohort.json").write_text(json.dumps({"seed": SEED, "eligible": len(pool), "skipped": skipped, "prs": out},
                                                 indent=1) + "\n")
    print("READY", len(out), "skipped", len(skipped), flush=True)


if __name__ == "__main__":
    main()
