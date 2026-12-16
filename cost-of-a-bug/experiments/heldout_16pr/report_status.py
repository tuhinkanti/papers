"""Render the status and final estimates beside the frozen study receipts."""
import os
import time
from datetime import datetime
from freeze import ROOT,read

def render():
    status=read(ROOT/'status.json')
    lines=['# TraceCR held-out context and effort study','',datetime.now().astimezone().strftime('Updated %Y-%m-%d %H:%M %Z'),'',
           f"{status['participant_terminal']} of {status['scheduled']} scheduled reviews have terminal records.",'',
           '| Model | Scheduled | Delivered | Other terminal outcomes |','|---|---:|---:|---|']
    for m,counts in status['model_status'].items():
        outcomes=', '.join(f'{k} ({v})' for k,v in counts.items() if k not in {'DELIVERED','started_without_record','not_started'})
        lines.append(f"| {m} | {sum(counts.values())} | {counts.get('DELIVERED',0)} | {outcomes or '—'} |")
    lines.extend(['','Judging: '+', '.join(f'{v} {k.lower()}' for k,v in status['judge_status'].items())+'.','',
                  'Sol and Luna use the validated tool-free transport. Neon and Hydrogen use headless Antigravity; the runner excludes reviews whose event streams show extra steps or turns.',
                  '','[Frozen schedule and packet fingerprints](lock.json) · [Participant log](participant.log) · [Judge log](judge.log)'])
    result=ROOT/'results.json'
    if result.is_file():
        lines+=['','## Held-out results','','Interaction is (high − low) on relevant context minus (high − low) on control context. Values below are percentage points, with repository-cluster bootstrap intervals.','','| Model | Interaction | Nominal 95% interval | PRs with complete judgments |','|---|---:|---:|---:|']
        for m,row in read(result).items():
            v=row['complete_judgment_interaction']
            if v:lines.append(f"| {m} | {100*v['mean']:.2f} | [{100*v['ci95'][0]:.2f}, {100*v['ci95'][1]:.2f}] | {v['pr_count']} |")
            else:lines.append(f'| {m} | unavailable | unavailable | 0 |')
        lines+=['','[Full estimates, missing-judgment bounds, length checks and per-reference comparisons](results.json)']
    crosscheck = ROOT/'crosscheck.json'
    if result.is_file() and crosscheck.is_file():
        lines.extend(['', '## Finding volume, pool precision and review burden',
                      '', 'Post-hoc audit of 759 scored deliveries. Arrows show low to high effort. Raw precision is the fraction of emitted findings matched to positive AACR references by the single judge. Trap hits count matches to expert-rejected references. Each replicate contributes its own findings.',
                      '', '| Model | Context | Findings/review | Raw pool precision | Trap hits | Mean wall time (s) |',
                      '|---|---|---:|---:|---:|---:|'])
        cross = read(crosscheck)
        for model, metrics in cross.items():
            for ctx in ('diff','relevant','control'):
                low,high = [metrics['arms'][ctx+'|'+e] for e in ('low','high')]
                lines.append(f"| {model} | {ctx} | {low['findings_per_review']:.2f} → {high['findings_per_review']:.2f} | {low['raw_pool_precision']:.1%} → {high['raw_pool_precision']:.1%} | {low['trap_matches']} → {high['trap_matches']} | {low['mean_wall_seconds']:.0f} → {high['mean_wall_seconds']:.0f} |")
        lines.extend(['', '### Equal-volume sensitivity and context balance', '',
                      'For each delivered PR/replicate pair, retain a uniformly random subset of each review equal in size to the shorter list. The expected positive matches are retained count × positive matches / emitted findings, with zero assigned when the shorter list is empty. The table shows the exact expectation, averaged first within PR and then across PRs. This exploratory calculation conditions on output volume. A prospectively capped reviewer could choose different findings.',
                      '', '| Model | Relevant-context recall gain (pp) | At equal volume (pp) | High-effort triples passing input check / available | PRs passing in both reps |',
                      '|---|---:|---:|---:|---:|'])
        for model, metrics in cross.items():
            pair = metrics['equal_volume']['relevant']
            balance = metrics['length_balance']
            lines.append(f"| {model} | {100*pair['observed_delta']:+.2f} | {100*pair['expected_thinned_delta']:+.2f} | {balance['pass_count']}/{balance['complete_high_effort_triples']} | {balance['both_replicates_pass']} |")
        lines.extend(['', 'The 2% check uses the relevant-minus-diff token increment as denominator. Neon had 29 complete triples, including seven with a nonpositive increment. One of the 22 positive-denominator comparisons passed. Its signed discrepancy range describes the estimated increment, not the total prompt.',
                      '', 'High effort increased known-defect coverage and comment volume for Sol, Neon and Hydrogen. The pilot and held-out experiments used different context sizes and comparators. Relevance, length and truncation effects remain unresolved. All four primary interaction intervals include zero after adjustment for multiple comparisons.',
                      '', 'A single uncalibrated Claude judge scored the held-out findings. This defect-only cohort provides neither independent validity judgments for unmatched findings nor a clean-PR false-alarm estimate. These limits preclude a net-utility conclusion.',
                      '', '[All arm counts, trap shares and follow-up contrasts](crosscheck.json) · [Reproduce the cross-check](crosscheck.py)'])
    tmp=ROOT/'STATUS.tmp'
    tmp.write_text('\n'.join(lines)+'\n');os.replace(tmp,ROOT/'STATUS.md')
    return result.is_file()
while not render():
    time.sleep(45)
