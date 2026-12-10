"""CPU owner/finalization boundaries. No model, socket or Docker is started."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import discovery as d
import launch as l

class Tests(unittest.TestCase):
    def exercise(self,kind):
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp);(output/"capture").mkdir()
            slot={"id":"synthetic-1","arm":"time6","task_id":"synthetic","trial":1}
            (output/"binding.json").write_text('{}')
            (output/"returned.patch").write_text('synthetic patch')
            native={"resolved":kind=="pass","test_exit_code":0 if kind=="pass" else 1,"termination":"completed", "infrastructure_error":None,
                "returned_patch_sha256":d.digest(output/"returned.patch"),"agent_seconds":1,"setup_seconds":1,"verifier_seconds":1,"cleanup_seconds":1}
            if kind=="budget":native.update(termination="time_budget",test_exit_code=-1)
            if kind=="infrastructure":native.update(infrastructure_error="ConnectionError")
            if kind=="overrun":native.update(agent_seconds=500)
            if kind=="patch_mismatch":native.update(returned_patch_sha256="0"*64)
            (output/"verifier.json").write_text(json.dumps(native))
            (output/"capture/0001-incoming.body").write_text('{"messages":[{"role":"user"}],"tools":[]}')
            if kind!="missing":(output/"capture/0001-meta.json").write_text('{broken' if kind=="malformed" else json.dumps({"complete":True,"generation_forwarded":True,"usage":{"completion_tokens":3}}))
            ref=lambda p:{"path":str(p),"sha256":d.digest(p)}
            with patch.object(d,"reference",ref),patch.object(l,"reference",ref):
                result=l.finalize(output,slot,{"cleanup_seconds":2})
            self.assertEqual(result["cleanup_seconds"],3)
            return result
    def test_pass_requires_evidence_and_patch_identity(self):
        self.assertTrue(self.exercise("pass")["evidence_complete"])
        self.assertFalse(self.exercise("patch_mismatch")["evidence_complete"])
    def test_clean_budget_failure_preserved(self):
        self.assertEqual(self.exercise("budget")["status"],"FAIL")
    def test_infrastructure_is_separate(self):
        self.assertEqual(self.exercise("infrastructure")["status"],"ERROR")
    def test_missing_and_malformed_never_claim_zero_cost(self):
        for kind in ("missing","malformed"):
            self.assertFalse(self.exercise(kind)["evidence_complete"])
    def test_phase_overrun_blocks(self):
        self.assertTrue(self.exercise("overrun")["phase_overrun"])
    def test_default_does_not_execute(self):
        with patch.object(l,"preflight",lambda:{"mode":"dry","next_run":None}),patch.object(l,"execute",side_effect=AssertionError("would execute")),patch.object(l.sys,"argv",["launch"]):l.main()
    def test_wrong_slot_cannot_execute(self):
        with patch.object(l,"preflight",lambda:{"next_run":{"id":"next"}}),patch.object(l,"execute",side_effect=AssertionError("would execute")),patch.object(l.sys,"argv",["launch","--execute","--run-id","wrong"]):
            with self.assertRaises(ValueError):l.main()
    def test_stop_requires_recorded_linux_owner(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(l.subprocess,"run",side_effect=AssertionError("would signal")):
            self.assertFalse(l.stop_linux_owner(Path(tmp)))

if __name__=="__main__":unittest.main(verbosity=2)
