"""Build the field handoff from local study results and validated human returns."""
import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELD = HERE.parent
sys.path.insert(0, str(HERE / "human"))
import score as human

WAVE = Path.home() / "Documents/Code Review Improvements/human_packets"
P1 = "Packet1_TraceCR_Top2"
P2 = "Packet2_TraceCR_CleanTax"
SLOTS = ((P1, "prior17_RaterA"), (P1, "RaterA_Remaining13"), (P1, "RaterA"), (P1, "RaterB"),
         (P2, "RaterA"), (P2, "RaterB"))


def inputs(wave):
    fields = [HERE/"human/returned/ratings.json", HERE/"human/organizer.json",
              FIELD/"prospective-panel/score.json", FIELD/"prospective-panel/monitor.json",
              FIELD/"prospective/review-queue/status.json", FIELD/"prospective/status.json",
              HERE/"field_readout.json", HERE/"cost/accounting.json"]
    private = wave/"ORGANIZER_PRIVATE"
    return fields + [private/"keys"/f"{k}_key.json" for k in (P1,P2)] + [
        private/"completed_ratings"/filename(k,s) for k,s in SLOTS]


def filename(k,slot):
    return ("Packet1_prior17_RaterA" if slot=="prior17_RaterA" else k+"_"+slot)+"-final.json"


def atomic(p,text):
    if p.is_file() and p.read_text()==text:
        return
    with tempfile.NamedTemporaryFile("w",dir=p.parent,delete=False) as f:
        f.write(text)
        tmp = f.name
    os.replace(tmp,p)


def filled(a,k):
    return isinstance(a.get(k),str) and bool(a[k].strip())


def validate_wave(wave,k,slot,key):
    items=key["items"]
    prior=slot=="prior17_RaterA"
    if prior:
        ids={i["prior_rater_A_id"] for i in items if i["in_prior_17_luna_audit"]}
        packet="tracecr-rater-a-df130fa2c6e389f4"
    else:
        expected_slot = "RaterA(Remaining13)" if slot=="RaterA_Remaining13" else slot
        role="rater_B_id" if slot=="RaterB" else "rater_A_id"
        ids={i[role] for i in items if slot!="RaterA_Remaining13" or not i["in_prior_17_luna_audit"]}
        form=(wave/"FOR_RATERS"/f"{k}_{slot}.html").read_text()
        packet=json.loads(re.search(r'const key=("[^"]+")',form).group(1))
    target=wave/"ORGANIZER_PRIVATE/completed_ratings"/filename(k,slot)
    if not target.exists():
        return "awaiting return",None
    a=human.read(target)
    if not (a.get("exportType")=="final" and a.get("packet")==packet and filled(a,"rater") and
            filled(a,"date") and filled(a,"exportedAt") and isinstance(a.get("answers"),dict) and set(a["answers"])==ids):
        raise ValueError("invalid final metadata or ID roster")
    if not prior and (a.get("raterSlot")!=expected_slot or a.get("packetId")!=k):
        raise ValueError("wrong assigned packet or rater slot")
    if k==P1 and (a.get("stage")!=2 or not filled(a,"lockedAt")):
        raise ValueError("first-stage ratings were not locked")
    for row in a["answers"].values():
        if not isinstance(row,dict) or not filled(row,"evidence"):
            raise ValueError("incomplete item evidence")
        if k==P1:
            v=row.get("validity");defect=v=="valid defect"
            valid=(v in {"valid defect","valid minor suggestion","incorrect","insufficient evidence"} and
                   row.get("match") in {"same issue","different issue","uncertain"} and filled(row,"reason"))
            allowed={"P0","P1","P2","P3","uncertain"} if defect else {"N/A"}
        else:
            v=row.get("classification");valid=v in {"TRUE_DEFECT","NITPICK","FALSE_POSITIVE","INSUFFICIENT_EVIDENCE"}
            allowed={"P0","P1","P2","P3"} if v=="TRUE_DEFECT" else {"N/A"}
        if not valid or row.get("priority") not in allowed:
            raise ValueError("invalid item labels")
    return f"validated {len(ids)} of {len(ids)}", " ".join(a["rater"].casefold().split())


def wave_lines(wave):
    result=[];ids={};assignments={}
    for k,slot in SLOTS:
        try:
            key=human.read(wave/"ORGANIZER_PRIVATE/keys"/f"{k}_key.json")
            status,ids[k,slot]=validate_wave(wave,k,slot,key)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            status="unavailable or failed packet/label validation";ids[k,slot]=None
        assignments[k+"/"+slot]=status
        result.append(f"| {k.split('_')[0]} | {slot} | {status} |")
    a17=ids[P1,"prior17_RaterA"];a13=ids[P1,"RaterA_Remaining13"]
    a=ids[P1,"RaterA"] or (a17 if a17 and a17==a13 else None)
    complete=True
    for k,ra in [(P1,a),(P2,ids[P2,"RaterA"])]:
        rb=ids[k,"RaterB"]
        complete = complete and bool(ra and rb and ra!=rb)
        summary=("two complete assigned returns with distinct recorded rater identifiers" if ra and rb and ra!=rb else
                 "independent assigned returns incomplete or identifiers require reconciliation")
        result.append(f"| {k.split('_')[0]} | A and B | {summary} |")
    return result,complete,assignments


def field_human():
    root=HERE/"human";target=root/"returned/ratings.json"
    roster=human.read(root/"organizer.json")["inventory"]
    n=sum(len(v["comments"]) for v in roster.values())
    if not target.is_file():
        return [f"Awaiting a field export. The current packet contains {n} distinct comments on {len(roster)} PRs. Human outcomes remain pending."],False,{"status":"awaiting export","rated":0,"current_comments":n}
    scored_file=root/"returned/scored.json"
    if scored_file.exists() and os.path.samefile(target,scored_file):
        raise ValueError("Human export and derived score must be separate files")
    try:
        scored=human.score(target,root)
    except (KeyError,ValueError,TypeError,OSError) as e:
        return [f"The submitted field export failed {type(e).__name__} validation. Human outcomes remain pending."],False,{"status":"invalid","rated":0,"current_comments":n}
    atomic(scored_file,json.dumps(scored,indent=2,sort_keys=True)+"\n")
    disp=scored["comment_dispositions"]; rated=disp.get("rated",0)
    lines=[f"{rated}/{n} field comments have completed judgments. Dispositions: "+", ".join(f"{k} {v}" for k,v in sorted(disp.items()))+".",
           "Human assessment counts by verdict: "+(", ".join(f"{k} {v}" for k,v in sorted(scored["distinct_rated_behaviors_by_verdict"].items())) or "none")+".",
           "[Validated human outcomes by PR, policy and eligible roster](human/returned/scored.json)."]
    for name,data in sorted(scored["common_roster"].items()):
        lines.append(f"- {name}: human common priced roster {len(data['complete_prs'])} PRs.")
        for model,r in sorted(data["by_model"].items()):
            outcomes=[f"{policy} {v['bugs']['supported']}/{v['p0p1']['supported']}"
                      for policy,v in sorted(r["policies"].items())]
            if outcomes:
                lines.append(f"    - {model} confirmed bugs / P0-P1 by policy: "+", ".join(outcomes)+".")
    complete = n > 0 and rated == n and sum(disp.values()) == n
    return lines,complete,{"status":"all current comments rated" if complete else "incomplete",
                           "rated":rated,"current_comments":n,"dispositions":disp,
                           "export_sha256":scored["export_sha256"],"rated_packet_version":scored["rated_packet_version"]}


def dollars(cells,key):
    return Decimal(sum(v[key] for v in cells.values()))/Decimal(10**9)


def main(wave):
    read=human.read
    observed=read(FIELD/"prospective/status.json"); monitor=read(FIELD/"prospective-panel/monitor.json")
    queue=read(FIELD/"prospective/review-queue/status.json");panel=read(FIELD/"prospective-panel/score.json")
    field=read(HERE/"field_readout.json");cost=read(HERE/"cost/accounting.json")["cohorts"]
    cutoff=datetime.fromisoformat(observed["window"][1].replace("Z","+00:00"))
    phase="Open for enrollment" if datetime.now(timezone.utc)<cutoff else "Enrollment window elapsed"
    if phase!="Open for enrollment":
        phase += "; closing census " + ("complete" if queue["closing_census_complete"] else "outstanding")
    lines=["# OpenFeature field status · What does it cost an AI reviewer to find a bug?","",f"**{phase}.** Intake through {observed['as_of']}. The intake window ends {observed['window'][1]}. The judge coordinator reports “{monitor['stage']}”.",
           "",f"{observed['new_openings']} openings, {observed['observed_eligible']} observed eligible and {observed['verified_pins']} verified pins. The primary cohort has {len(panel['primary_eligible'])} new, previously unexposed PRs. Baseline drafts are supplemental.","",
           "| Cohort | PRs | Complete reviews | Complete and silent | Any comment observed | Incomplete with no comment yet |","|---|---:|---:|---:|---:|---:|"]
    for name,data in [("November replay",field["november"]["coverage"]["all"]),("Prospective primary",field["prospective"]["eligible_primary"]["all"])]:
        lines.append("| "+name+" | "+" | ".join(str(data[k]) for k in ["prs","complete","complete_no_comment","any_comment_observed","incomplete_no_comment_yet"])+" |")
    lines+=["","### Machine panels and known review spend",""]
    for name,profile in panel["profiles"].items():
        primary=profile["complete_primary"]
        missing=Counter(why for pr,why in profile["unscored_by_pr"].items() if pr in panel["primary_eligible"])
        reasons=", ".join(f"{why} ({count})" for why,count in sorted(missing.items())) or "none"
        lines.append(f"- {name} panel: {len(primary['complete_prs'])}/{len(panel['primary_eligible'])} primary PRs complete. Missing: {reasons}.")
        for policy, row in sorted(primary["policies"].items()):
            if row["bugs"]["panel_count"] or row["p0p1"]["panel_count"]:
                lines.append(f"    - {policy}: {row['bugs']['panel_count']} panel-supported bugs, {row['p0p1']['panel_count']} P0/P1.")
        if primary["complete_prs"] and not any(row["bugs"]["panel_count"] or row["p0p1"]["panel_count"] for row in primary["policies"].values()):
            lines.append("    - All policy totals on completed PRs are zero panel-supported bugs and zero P0/P1.")

    lines+=["","| Cohort and reviewer | Known attempted USD | Known delivered USD | Delivered USD with all input uncached |","|---|---:|---:|---:|"]
    nov=cost["november"]["gpt-6-luna"]["all"]
    lines.append(f"| November Luna | {dollars(nov,'adjusted'):.7f} | {dollars(nov,'adjusted'):.7f} | {dollars(nov,'uncached'):.7f} |")
    for name,v in cost["prospective"].items():
        broad=v["all_verified_planned"];d=v["all_delivered"]
        lines.append(f"| Prospective {name} | {dollars(broad,'adjusted'):.7f} | {dollars(d,'adjusted'):.7f} | {dollars(d,'uncached'):.7f} |")
    field_lines, field_complete, field_state=field_human()
    wave_rows, wave_complete, wave_state=wave_lines(wave)
    lines+=["","Totals pool the three scheduled arms and exclude missing prices. [Cost and coverage details](cost/COST_ACCOUNTING.md) · [Cohort and adjudication summary](../prospective-panel/SUMMARY.md).",
            "","### Returned human assessments","",*field_lines,"","| Benchmark packet | Assignment | Return status |","|---|---|---|",*wave_rows,"",
            "Packet 1 A accepts either a complete 30-item export or both matching 17- and 13-item returns. Distinct rater identifiers alone do not establish independence. Keep field, benchmark, and machine judgments separate. Publication requires author review of the final evidence, missing outcomes and limitations."]
    readiness={"field_human_complete":field_complete,"wave1_packets_complete":wave_complete,
               "field":field_state,"wave1_assignments":wave_state,"intake_as_of":observed["as_of"],
               "intake_end_utc":observed["window"][1],"closing_census_complete":queue["closing_census_complete"],
               "judge_stage":monitor["stage"],"scope":"Human-return coverage only; manuscript release requires author review."}
    atomic(HERE/"release-readiness.json",json.dumps(readiness,indent=2,sort_keys=True)+"\n")
    atomic(HERE/"FIELD_STATUS.md","\n".join(lines)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wave-root",type=Path,default=WAVE)
    main(parser.parse_args().wave_root)
