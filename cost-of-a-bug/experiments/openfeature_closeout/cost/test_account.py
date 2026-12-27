from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

import account


class CostTests(unittest.TestCase):
    def setUp(self):
        self.luna_plan = {
            "pricing_nanousd_per_token":{"input":100,"read":10,"write_30m":125,"write_12h":250,"output":500},
            "context_window":1_050_000,"long_input_threshold":272_000,"output_cap":8192}
        self.luna = {"input_tokens":100,"input_tokens_details":{"cached_tokens":30,"cache_write_tokens":20,
                     "cache_write_tokens_details":{"ttl_30m_tokens":5,"ttl_12h_tokens":15}},
                     "output_tokens":10,"output_tokens_details":{"reasoning_tokens":8},"total_tokens":110}
        self.sonnet_plan = {"list_nanousd_per_token":{"input_tokens":2000,"cache_read_input_tokens":100,
                            "ephemeral_5m_input_tokens":2500,"ephemeral_1h_input_tokens":4000,"output_tokens":10000}}
        self.sonnet={"input_tokens":50,"cache_read_input_tokens":30,"cache_creation_input_tokens":20,
                     "cache_creation":{"ephemeral_5m_input_tokens":5,"ephemeral_1h_input_tokens":15},
                     "output_tokens":10,"service_tier":"standard","output_tokens_details":{"thinking_tokens":8}}

    def test_luna_disjoint_pricing(self):
        r = account.price(account.LUNA,self.luna,self.luna_plan)
        self.assertEqual((r["adjusted"],r["uncached"],r["input"],r["output"]),(14675,15000,100,10))

    def test_luna_long_context(self):
        self.luna_plan["long_input_threshold"] = 99
        r=account.price(account.LUNA,self.luna,self.luna_plan)
        self.assertEqual((r["adjusted"],r["uncached"]),(26850,27500))

    def test_sonnet_disjoint_pricing(self):
        r = account.price(account.SONNET,self.sonnet,self.sonnet_plan)
        self.assertEqual((r["adjusted"],r["uncached"],r["input"]),(275500,300000,100))

    def test_invalid_partition_and_nonstandard_service(self):
        bad=deepcopy(self.luna)
        bad["input_tokens_details"]["cached_tokens"]=95
        with self.assertRaises(ValueError):
            account.price(account.LUNA,bad,self.luna_plan)
        for k,v in (("service_tier","priority"),("cache_creation_input_tokens",60),("output_tokens",True)):
            with self.subTest(k=k), self.assertRaises(ValueError):
                account.price(account.SONNET,{**self.sonnet,k:v},self.sonnet_plan)

    def test_missing_receipt_stays_unknown(self):
        with TemporaryDirectory() as root:
            p=Path(root)
            r=account.one_cell(p,account.LUNA,"pr","high",None,p/"unrun")
            self.assertEqual((r["status"],r["pricing"]),("NO_RECEIPT",None))
            s=account.summarize([r])["high"]
            self.assertEqual((s["known_prices"],s["missing_prices"]),(0,1))
            with self.assertRaises(ValueError):
                account.economic_table([r])

    def test_order_independent_of_listing(self):
        rows=[dict(pr="pr",arm=a,planned_position=i,started=t)
              for i,(a,t) in enumerate((("low1","003"),("high","001"),("low2","002")),1)]
        order=account.by_position(rows)
        self.assertEqual(order["observed"]["pr"],["high","low2","low1"])
        self.assertEqual(order["complete_mismatch"],["pr"])
        self.assertEqual(account.by_position(rows[:-1])["incomplete_order"],["pr"])

    def test_combined_low_dedup_and_zero_denominator(self):
        rows=[]
        outcomes={}
        for a in account.ARMS:
            rows.append(dict(pr="pr",arm=a,status="DELIVERED",pricing=account.price(account.LUNA,self.luna,self.luna_plan)))
            outcomes[a]=(1,0,account.usd(14675))
        outcomes["low1+low2"]=(1,0,account.usd(2*14675))
        r=account.economic_table(rows,outcomes)["low1+low2"]
        self.assertEqual((r["bugs"],r["adjusted"],r["uncached"],r["adjusted_usd_per_p0p1"]),(1,29350,30000,None))

    def test_original_cost_and_machine_scoring_round_trip(self):
        if not (account.FIELD/"field-ledger/cells").exists():
            self.skipTest("native OpenFeature receipts unavailable")
        data=account.build(account.FIELD)
        json.dumps(data)
        table=data["cohorts"]["november"][account.LUNA]["matched"]
        self.assertEqual([table[a]["adjusted"] for a in account.ARMS],[10350200,23828200,10607200])
        self.assertEqual([table[a]["bugs"] for a in account.ARMS],[5,1,4])
        self.assertTrue(all(r["adjusted"]==r["uncached"] for r in table.values()))
        self.assertIn("Receipt coverage",account.report(data))


if __name__ == "__main__":
    unittest.main()
