import unittest
from collection_remaining_environment_batch import selection


class SelectionTests(unittest.TestCase):
    def test_frozen_order_and_all_exclusions_are_retained(self):
        ids=['old','missing','malformed','ready']
        roster={'selected':[{'instance_id':x,'repository':'repo/'+x} for x in ids]}
        images={x:{'state':'MANIFEST_RESOLVED','compressed_layer_bytes':1} for x in ids}
        images['missing']['state']='IMAGE_NOT_FOUND'
        audit={x:{'patches':[{'git_parse_state':'PARSES'},{'git_parse_state':'EMPTY_PATCH'}]} for x in ids}
        audit['malformed']['patches'][0]['git_parse_state']='REJECTED'
        rows=selection(roster,images,audit,{'old':'prior_receipt'})
        self.assertEqual([r['instance_id'] for r in rows],ids)
        self.assertEqual([r['instance_id'] for r in rows if r['eligible_for_this_cpu_batch']],['ready'])
        self.assertTrue(all(r['reasons'] for r in rows[:3]))
    def test_unresolved_audit_is_not_a_pass(self):
        rows=selection({'selected':[{'instance_id':'x','repository':'r'}]},
                       {'x':{'state':'MANIFEST_RESOLVED'}},
                       {'x':{'patches':[{'git_parse_state':'TOOL_ERROR'}]}},{})
        self.assertFalse(rows[0]['eligible_for_this_cpu_batch'])


if __name__=='__main__':unittest.main(verbosity=2)
