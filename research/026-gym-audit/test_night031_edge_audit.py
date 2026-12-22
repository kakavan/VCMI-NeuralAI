import unittest
from night031_edge_audit import classify,REL

def obs(src,dst,attrs):
    return {"nodes":{"Unit":[1,2],"Action":[3,4]},"active_action_ids":[0,1],"edges":{REL:{"index":[src,dst],"attrs":attrs}}}

class Tests(unittest.TestCase):
    def test_permutation(self):
        a=obs([0,1],[0,1],[[1,0],[0,1]])
        b=obs([1,0],[1,0],[[0,1],[1,0]])
        self.assertEqual(classify(a,b)["category"],"edge_order_only")
    def test_source_only_swap_changes_target(self):
        a=obs([0,1],[0,1],[[1,0],[0,1]])
        b=obs([1,0],[0,1],[[1,0],[0,1]])
        self.assertEqual(classify(a,b)["category"],"semantic_or_other_difference")
    def test_same_target_and_attrs(self):
        a=obs([0,1],[0,0],[[1,0],[1,0]])
        b=obs([1,0],[0,0],[[1,0],[1,0]])
        self.assertEqual(classify(a,b)["category"],"edge_order_only")
    def test_attributes(self):
        a=obs([0,1],[0,1],[[1,0],[0,1]])
        b=obs([1,0],[1,0],[[1,0],[0,1]])
        self.assertEqual(classify(a,b)["category"],"semantic_or_other_difference")
    def test_multiplicity(self):
        a=obs([0,0,1],[0,0,0],[[1,0]]*3)
        b=obs([0,1,1],[0,0,0],[[1,0]]*3)
        self.assertEqual(classify(a,b)["missing_count"],1)
        self.assertEqual(classify(a,b)["added_count"],1)
    def test_other_field(self):
        a=obs([0,1],[0,0],[[1,0]]*2)
        b=obs([1,0],[0,0],[[1,0]]*2)
        b["active_action_ids"]=[1,0]
        self.assertFalse(classify(a,b)["other_fields_equal"])
if __name__=="__main__":unittest.main()
