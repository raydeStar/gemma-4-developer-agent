"""Synthetic decisions, malformed evidence, interruption and accounting tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import discovery as d

class Tests(unittest.TestCase):
    def setUp(self):
        self.study=d.load(d.HERE/"discovery-plan.json")["studies"][0]
    def rows(self,statuses):
        return [{**self.study["schedule"][i],"status":s,"measurement":"REAL_OBSERVED","evidence_complete":True} for i,s in enumerate(statuses)]
    def test_empty_schedules_target_control(self):
        self.assertEqual(d.decide(self.study,[])["next_run"]["id"],"time-1-1")
    def test_target_fail_rejects_without_control(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","FAIL"]))["decision"],"REJECTED_TARGET")
    def test_target_tie_rejects(self):
        self.assertEqual(d.decide(self.study,self.rows(["PASS","PASS"]))["decision"],"REJECTED_TARGET")
    def test_target_win_admits_candidate_control(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS"]))["next_run"]["id"],"time-1-3")
    def test_control_loss_rejects(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS","FAIL","PASS"]))["decision"],"REJECTED_REGRESSION")
    def test_control_tied_fail_is_not_preserved(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS","FAIL","FAIL"]))["decision"],"REJECTED_REGRESSION")
    def test_first_panel_admits_full_repeat(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS","PASS","PASS"]))["next_run"]["id"],"time-2-1")
    def test_complete_repeat_survives(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS","PASS","PASS"]*2))["decision"],"REPEATED_DEVELOPMENT_SURVIVOR")
    def test_repeat_target_failure_rejects(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","PASS","PASS","PASS","FAIL","FAIL"]))["decision"],"REJECTED_TARGET")
    def test_infrastructure_not_rejection(self):
        self.assertEqual(d.decide(self.study,self.rows(["ERROR"]))["decision"],"BLOCKED")
    def test_missing_tokens_block_a_win(self):
        rows=self.rows(["FAIL","PASS"]);rows[1]["evidence_complete"]=False
        self.assertEqual(d.decide(self.study,rows)["decision"],"BLOCKED")
    def test_synthetic_cannot_gain(self):
        rows=self.rows(["FAIL","PASS"]);rows[1]["measurement"]="SYNTHETIC_CPU"
        self.assertEqual(d.decide(self.study,rows)["decision"],"BLOCKED")
    def test_substitution_and_retry_block(self):
        for key,value in [("task_id","fake"),("id","time-1-1"),("trial",2)]:
            rows=self.rows(["FAIL","PASS"]);rows[1][key]=value
            self.assertEqual(d.decide(self.study,rows)["decision"],"BLOCKED")
    def test_unscheduled_continuation_blocks(self):
        self.assertEqual(d.decide(self.study,self.rows(["FAIL","FAIL","PASS"]))["decision"],"BLOCKED")
    def test_cpu_rejection_never_launches(self):
        self.assertIsNone(d.decide(self.study,[],"REJECTED_TOOL_BUDGET")["next_run"])
    def test_complete_root_summary_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for i,tools in [(1,[{"function":{"name":"read_file"}}]),(2,[])]:
                (folder/f"{i:04d}-incoming.body").write_text(json.dumps({"messages":[{"role":"user","content":"synthetic"}],"tools":tools}))
                (folder/f"{i:04d}-meta.json").write_text(json.dumps({"complete":True,"generation_forwarded":True,"usage":{"completion_tokens":3},"stop_type":"eos"}))
            with patch.object(d,"reference",lambda p:{"path":str(p),"sha256":d.digest(p)}): result=d.request_accounting(folder)
            self.assertEqual((result["physical_requests"],result["completion_tokens"]),(2,6));self.assertTrue(result["complete"])
            self.assertEqual(result["requests"][1]["kind"],"summary")
    def test_truncated_request_metadata_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);(folder/"0001-incoming.body").write_text('{"messages":[{"role":"user"}]}')
            with patch.object(d,"reference",lambda p:{"path":str(p),"sha256":d.digest(p)}): result=d.request_accounting(folder)
            self.assertFalse(result["complete"]);self.assertEqual(result["unknown_token_requests"],1)
    def test_empty_capture_is_not_zero_cost_win(self):
        with tempfile.TemporaryDirectory() as tmp:self.assertFalse(d.request_accounting(Path(tmp))["complete"])
    def test_malformed_capture_does_not_guess(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);(folder/"0001-incoming.body").write_text('{broken')
            with self.assertRaises(json.JSONDecodeError):d.request_accounting(folder)
    def test_tampered_reference_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"receipt.json";p.write_text('{}')
            ref={"path":"receipt.json","sha256":d.digest(p)};p.write_text('{"edited":true}')
            with self.assertRaises(ValueError):d.check_ref(ref,root)
    def test_missing_real_runs_keep_schema_one_gate_blocked(self):
        import sys
        sys.path.insert(0,str(d.ROOT/"official/probes"))
        from test_promotion_gate import Fixture
        with tempfile.TemporaryDirectory() as tmp:
            fixture=Fixture(Path(tmp));fixture.evidence["runs"]=[]
            result=fixture.assess()
            self.assertEqual(result["decision"],"BLOCKED")
            self.assertFalse(result["promotion_review_ready"])

if __name__=="__main__":unittest.main(verbosity=2)
