import json
import unittest
from stage_collection_inputs import decode_selected,metadata_header


class IntakeTests(unittest.TestCase):
    def row(self,iid='fixture'):
        return dict(instance_id=iid,user='owner',repo='repo',language='python',workdir='/workspace/repo',
                    image_url='image:'+iid,parent_commit='a'*40,github_url='https://example.invalid/repo')
    def test_unselected_malformed_body_is_never_decoded(self):
        raw=json.dumps(self.row('unselected')).encode()
        raw=raw[:raw.index(b', "parent_commit"')]+b', "patch": INVALID PROTECTED BODY'
        self.assertIsNone(decode_selected(raw,{'fixture':self.row()},lambda h:None))
    def test_reserved_selected_body_is_rejected_before_decode(self):
        raw=json.dumps(self.row()).encode()
        raw=raw[:raw.index(b', "parent_commit"')]+b', "patch": INVALID PROTECTED BODY'
        def reject(_):raise PermissionError('Synthetic reserved task')
        with self.assertRaises(PermissionError):decode_selected(raw,{'fixture':self.row()},reject)
    def test_selected_identity_must_match_before_body_use(self):
        raw=self.row();expected=self.row();expected['repo']='different'
        with self.assertRaises(ValueError):decode_selected(json.dumps(raw).encode(),{'fixture':expected},lambda h:None)
    def test_selected_valid_body_and_six_metadata_fields(self):
        row=self.row();raw=json.dumps({**row,'problem_statement':'Synthetic task','patch':'Synthetic evaluator only'}).encode()
        self.assertEqual(len(metadata_header(raw)),6)
        self.assertEqual(decode_selected(raw,{'fixture':row},lambda h:None)['parent_commit'],'a'*40)


if __name__=='__main__':unittest.main(verbosity=2)
