import unittest
from checkpoint049_patch import patch,FUNCTION,ACTION
class PatchTests(unittest.TestCase):
    def test_capture_before_action(self):
        src=FUNCTION+'\n'+ACTION+'\n}\n'
        s=patch(src)
        self.assertLess(s.index('auto battleBytes'),s.index(ACTION))
        self.assertGreater(s.index('std::ofstream receipt'),s.index(ACTION))
        self.assertIn('reader.iser & independent;',s)
    def test_complete_bonus_types(self):
        src=FUNCTION+'\n'+ACTION+'\n}\n'
        s=patch(src)
        for header in ('BonusParameters.h','Propagators.h','Updaters.h'):
            self.assertIn('#include "../../lib/bonuses/'+header+'"',s)
    def test_missing(self):
        with self.assertRaises(ValueError):patch(FUNCTION+'\n}')
    def test_duplicate(self):
        with self.assertRaises(ValueError):patch(FUNCTION+'\n'+ACTION+'\n'+ACTION)
    def test_repatch(self):
        with self.assertRaises(ValueError):patch(patch(FUNCTION+'\n'+ACTION+'\n}'))
if __name__=='__main__':unittest.main()
