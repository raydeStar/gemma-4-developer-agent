import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import collection_environment_control_v3 as control


class AdmissionTests(unittest.TestCase):
    def test_exact_owner_grant_is_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);proposal=root/'proposal.json';grant=root/'grant.json'
            proposal.write_text(json.dumps({'task_ids':['one','two']}))
            with self.assertRaises(FileNotFoundError):control.validate_authorization(proposal,grant)
            authorization={'state':'OWNER_AUTHORIZED_ONE_CPU_REMEDIATION_ATTEMPT','proposal_sha256':control.sha(proposal.read_bytes()),
                           'task_ids':['one','two'],'owner_message':'Synthetic fixture authorization only.'}
            grant.write_text(json.dumps(authorization))
            self.assertEqual(control.validate_authorization(proposal,grant),control.sha(grant.read_bytes()))
            for changed in ({'proposal_sha256':'0'*64},{'task_ids':['one']},{'owner_message':''},{'state':'PROPOSED'}):
                grant.write_text(json.dumps({**authorization,**changed}))
                with self.subTest(changed=changed),self.assertRaises(ValueError):control.validate_authorization(proposal,grant)

    def test_extra_attempt_is_rejected_even_with_same_task_roster(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);old=root/'old';old.mkdir();(old/'plan.json').write_text(json.dumps({'instance_id':'one'}))
            marker=old/'execution-start.json';marker.write_text('{}')
            proposal={'task_ids':['one'],'prior_execution_markers':{'one':{'old/execution-start.json':control.sha(marker.read_bytes())}}}
            with patch.object(control,'ROOT',root):
                control.ensure_bound_prior_attempts('one',root,proposal)
                new=root/'new';new.mkdir();(new/'plan.json').write_text(json.dumps({'instance_id':'one'}));(new/'execution-start.json').write_text('{}')
                with self.assertRaises(ValueError):control.ensure_bound_prior_attempts('one',root,proposal)


if __name__=='__main__':unittest.main(verbosity=2)
