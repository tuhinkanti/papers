"""Offline synthetic checks. Real ratings are never created or inferred by these tests."""
import json
from pathlib import Path
import tempfile
import unittest
import score

class ImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.k="Psynthetic"
        items=[{"path":"demo.py","side":"right","start_line":1,"end_line":1,"comment":"Synthetic finding "+n} for n in ["1","2"]]
        for i in items:i.update(id="C"+score.fingerprint([self.k,i])[:16])
        self.ids=[i["id"] for i in items]
        self.patch="-return 1\n+return 0\n"; self.lines={"demo.py":{"HEAD:1":"return 0"}}
        self.data={"id":self.k,"comments":items,"diff":self.patch,"lines":self.lines}
        sha=score.hashlib.sha256(self.patch.encode()).hexdigest()
        self.data["source_fingerprint"]=score.fingerprint([sha,self.lines])
        self.key={"pr":"synthetic#1","cohort":"synthetic","packet_sha256":sha,
             "arms":{"demo":{"high":{"usd":"0.07","status":"DELIVERED","items":self.ids},
                "low1":{"usd":"0.02","status":"DELIVERED","items":[self.ids[0]]},
                "low2":{"usd":"0.02","status":"DELIVERED","items":[]}}},
             "original_comment_ids":{i:i for i in self.ids}}
        self.version=self.packet(self.root)
        self.group={"id":"Gsynthetic","verdict":"supported","priority":"P1","why":"Synthetic fixture only",
                    "members":self.ids,"path":"demo.py","location":"HEAD:1","quote":"return 0"}
        self.rated={"format":score.FORMAT,"packet_version":self.version,"cases":{self.k:{"skipped":[],"groups":[self.group]}}}
    def packet(self,path):
        k=self.k;inventory={k:{"source":self.data["source_fingerprint"],"comments":[c["id"] for c in self.data["comments"]]}}
        version=score.fingerprint(inventory);path.mkdir(parents=True,exist_ok=True)
        (path/"organizer.json").write_text(json.dumps({"schema":score.FORMAT,"cases":{k:self.key},"inventory":inventory,"version":version}))
        (path/"Rater-A.html").write_text('<script type="application/json" id="packet">'+json.dumps({"schema":score.FORMAT,"version":version,"cases":{k:self.data}})+'</script>')
        return version
    def run_score(self):
        export_path=self.root/"synthetic-test.json";export_path.write_text(json.dumps(self.rated));return score.score(export_path,self.root)
    def test_split_duplicate_priority_and_spend(self):
        second=dict(self.group,id="Gtwo",members=[self.ids[1]],priority="P2")
        self.rated["cases"][self.k]["groups"].append(second)
        result=self.run_score()["per_stratum_reviewer"]["synthetic"]["demo"]
        self.assertEqual(result["policies"]["high"]["bugs"]["supported"],2)
        self.assertEqual(result["policies"]["high"]["p0p1"]["supported"],1)
        self.assertEqual(result["paired_comparisons"]["high vs low1"]["bugs"]["usd_per_net_additional"],"0.05")
        self.assertEqual(result["policies"]["low1+low2"]["review_usd"],"0.04")
    def test_bad_quote_or_unknown_comment_rejected(self):
        self.group["quote"]="return 9"
        with self.assertRaisesRegex(ValueError,"quotation"):self.run_score()
        self.group["quote"]="return 0";self.group["members"]=["unknown"]
        with self.assertRaisesRegex(ValueError,"unknown"):self.run_score()
    def test_skips_drafts_and_empty_human_export(self):
        section=self.rated["cases"][self.k];section["skipped"]=[self.ids[1]]
        self.group.update(members=[self.ids[0]],why="")
        result=self.run_score()
        self.assertEqual(result["comment_dispositions"],{"draft":1,"skipped":1})
        self.assertFalse(result["per_stratum_reviewer"]["synthetic"]["demo"]["complete_prs"])
        self.rated["cases"]={}
        self.assertEqual(self.run_score()["comment_dispositions"],{"open":2})
    def test_older_export_remains_valid_and_new_claim_stays_open(self):
        self.packet(self.root/"versions"/"previous")
        base={k:v for k,v in self.data["comments"][0].items() if k!="id"};base["comment"]="Late receipt fixture"
        cid="C"+score.fingerprint([self.k,base])[:16];self.data["comments"].append(dict(base,id=cid))
        self.key["original_comment_ids"][cid]=cid;self.key["arms"]["demo"]["low2"]["items"]=[cid]
        latest=self.packet(self.root)
        result=self.run_score()
        self.assertEqual(result["latest_packet_version"],latest)
        self.assertEqual(result["rated_packet_version"],self.version)
        self.assertEqual(result["comment_dispositions"],{"open":1,"rated":2})

if __name__=="__main__":unittest.main()
