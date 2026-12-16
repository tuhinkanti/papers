"""Blindly grade the existing, unselected second low-effort review for every frozen PR and model."""
import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import experiment as study

JUDGE = 'glm-5.3'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def make_plan():
    original = study.load(study.ROOT / 'lock.json')
    assert original['grade_prompt'] == study.scorer.JUDGE_SYSTEM
    assert digest((study.ROOT / 'cohort.json').read_bytes()) == original['reference_manifest_sha256']
    tasks = []
    for pr in original['prs']:
        for model in original['models']:
            cell = study.rootcell(pr, model)
            receipt = cell / 'low2/result.json'
            result = study.load(receipt)
            assert result['model'] == model and result['effort'] == 'low'
            findings = study.list_for(result)
            prompt = study.scorer.build_judge_prompt(pr, study.PRS[pr]['reference_comments'], findings) if findings else None
            tasks.append(dict(pr=pr, model=model, receipt_sha256=digest(receipt.read_bytes()),
                              findings=findings, prompt_sha256=digest(prompt.encode()) if prompt else None))
    return dict(design='Post hoc. Fresh anonymous GLM matching of every nonempty raw second low pass. Same prompt, transport and one-to-one constraints as frozen grading. Grades for first low and high are reused. Main paired endpoint is the difference in new positive references beyond the same first low, normalized by PR reference count; raw counts and repository-cluster intervals accompany it. Separate analysis uses second low as anchor. Invalid deliveries and unresolved grades are labeled.',
                judge=JUDGE, effort='low', max_output_tokens=8192,
                system_sha256=digest(study.scorer.JUDGE_SYSTEM.encode()),
                primary_results_sha256=digest((study.ROOT/'results.json').read_bytes()),tasks=tasks)


def grade(task):
    pr, model = task['pr'], task['model']
    parent = HERE/'grades'/pr.replace('#','__')/model
    gradefile = parent/'grade.json'
    fs = task['findings']
    refs = study.PRS[pr]['reference_comments']
    grade = dict(status='OK', pairs=[], receipt_sha256=task['receipt_sha256'], prompt_sha256=task['prompt_sha256'])
    if gradefile.exists():
        prior = study.load(gradefile)
        assert prior['receipt_sha256'] == task['receipt_sha256'] and prior['prompt_sha256'] == task['prompt_sha256']
        return
    if fs is None:
        grade['status'] = 'NO_DELIVERY'
    elif fs:
        prompt = study.scorer.build_judge_prompt(pr, refs, fs)
        assert digest(prompt.encode()) == task['prompt_sha256']
        raw = study.send(parent/'judge', JUDGE, 'low', study.scorer.JUDGE_SYSTEM, prompt)
        study.quota(raw)
        try:
            if raw['status'] != 'DELIVERED':
                raise ValueError(raw['status'])
            pairs = study.scorer.parse_judge_matches(raw['text'])
            for key, limit in [('finding_idx',len(fs)), ('ref_idx',len(refs))]:
                ids = [pair[key] for pair in pairs]
                if len(ids) != len(set(ids)) or any(i < 0 or i >= limit for i in ids):
                    raise ValueError('Non-unique or out-of-range ' + key)
            grade['pairs'] = pairs
        except (TypeError, KeyError, ValueError) as exc:
            grade.update(status='UNRESOLVED', reason=str(exc))
    study.save(gradefile, grade)


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    args.add_argument('--run', action='store_true')
    opts = args.parse_args()
    plan = make_plan()
    study.freeze(HERE/'grading_plan.json',json.dumps(plan,sort_keys=True,indent=2).encode())
    print(len(plan['tasks']),'assignments;',sum(bool(t['findings']) for t in plan['tasks']),'nonempty reviews',flush=True)
    if opts.run:
        with (HERE/'grading.lock').open('a') as fd:
            fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
            # Bounded batches stop new dispatches on any provider quota error.
            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                for i in range(0,len(plan['tasks']),3):
                    list(pool.map(grade,plan['tasks'][i:i+3]))
                    print(min(i+3,len(plan['tasks'])),'accounted for',flush=True)
