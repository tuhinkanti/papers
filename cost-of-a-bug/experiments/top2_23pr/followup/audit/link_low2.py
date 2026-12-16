"""Organizer-only linkage for interpreting existing audit items after fresh-low grading."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLLOWUP = HERE.parent


def read(path):
    return json.loads(path.read_bytes())


def main():
    key = read(HERE/'organizer-key.json')
    rows = []
    for item in key['items']:
        slug = item['pr'].replace('#','__')
        grade = read(FOLLOWUP/'grades'/slug/'gpt-6-luna/grade.json')
        if grade['status'] == 'OK':
            result = 'matched' if item['ref_idx'] in {p['ref_idx'] for p in grade['pairs']} else 'unmatched'
        else:
            result = grade['status']
        rows.append({k:item[k] for k in ['rater_A','rater_B','pr','ref_idx','arm']} | {'fresh_low_grade':result})
    breakdown={arm:dict(Counter(r['fresh_low_grade'] for r in rows if r['arm']==arm))
               for arm in ('one_high','one_low')}
    output={'interpretation':'Organizer use after independent rating. Compare the same PR/reference index to the raw second low pass. A missing delivery or unresolved grade leaves the comparison unknown.', 'counts':breakdown,'items':rows}
    (HERE/'organizer-low2-linkage.json').write_text(json.dumps(output,indent=2)+'\n')
    print(breakdown)


if __name__ == '__main__':
    main()
