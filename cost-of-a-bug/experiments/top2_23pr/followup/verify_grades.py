"""Verify source/judge fingerprints and compare repeated judgments for identical inputs."""
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pairs(grade):
    return {(m['finding_idx'], m['ref_idx']) for m in grade['pairs']}


def verify():
    plan = read(HERE/'grading_plan.json')
    assert digest((ROOT/'results.json').read_bytes()) == plan['primary_results_sha256']
    statuses = Counter()
    repeats = []
    cost = 0
    priced_calls = 0
    calls = 0
    for task in plan['tasks']:
        rel = Path(task['pr'].replace('#', '__')) / task['model']
        cell = ROOT/'cells'/rel
        dest = HERE/'grades'/rel
        got = read(dest/'grade.json')
        assert digest((cell/'low2/result.json').read_bytes()) == got['receipt_sha256'] == task['receipt_sha256']
        statuses[got['status']] += 1
        if not task['findings']:
            assert got['status'] == ('OK' if task['findings'] == [] else 'NO_DELIVERY') and not got['pairs']
            continue
        calls += 1
        judge = dest/'judge'
        meta = read(judge/'request.json')
        req = meta['body']
        # The receipt writer sorts object keys. Restore the transport's original wire order.
        wire = {k: req[k] for k in ('model','messages','max_tokens','stream','reasoning_effort')}
        wire['messages'] = [{'role': m['role'], 'content': m['content']} for m in req['messages']]
        assert req == wire
        assert digest(json.dumps(wire, ensure_ascii=False, separators=(',',':')).encode()) == meta['request_sha256']
        system, prompt = req['messages']
        assert req['model'] == plan['judge'] and req['reasoning_effort'] == plan['effort'] and req['max_tokens'] == plan['max_output_tokens']
        assert digest(system['content'].encode()) == plan['system_sha256']
        assert digest(prompt['content'].encode()) == task['prompt_sha256'] == got['prompt_sha256']
        result = read(judge/'result.json')
        if got['status'] == 'OK':
            assert result['status']=='DELIVERED' and result['reported_model']==plan['judge']
        if result.get('cost_usd_reported') is not None:
            cost += result['cost_usd_reported']
            priced_calls += 1
        for old in sorted((cell/'grades').glob('*/request.json')):
            if req != read(old)['body']:
                continue
            before = read(old.parent/'grade.json')
            both_ok = before['status'] == got['status'] == 'OK'
            repeats.append({'cell':str(rel),'original_arm':old.parent.name,'original_status':before['status'],
                            'repeat_status':got['status'],'identical_pairs':pairs(before)==pairs(got) if both_ok else None})
    assert sum(statuses.values()) == len(plan['tasks']) == 69
    summary = {'assignments':sum(statuses.values()), 'grade_status_counts':dict(statuses),
               'judge_calls':calls, 'judge_calls_with_reported_price':priced_calls,
               'judge_reported_list_usd':cost, 'identical_request_comparisons':repeats,
               'identical_pair_sets_on_regrade':sum(r['identical_pairs'] is True for r in repeats),
               'both_grades_usable':sum(r['identical_pairs'] is not None for r in repeats)}
    (HERE/'grade_verification.json').write_text(json.dumps(summary,indent=2)+'\n')
    print({k:v for k,v in summary.items() if k!='identical_request_comparisons'}, 'repeat inputs:',len(repeats))


if __name__=='__main__':
    verify()
