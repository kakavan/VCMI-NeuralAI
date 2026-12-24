import unittest
from checkpoint049_patch import patch,patch_library,LIB_ANCHOR,FUNCTION,ACTION
class PatchTests(unittest.TestCase):
    def test_capture_before_action(self):
        src=FUNCTION+'\n'+ACTION+'\n}\n'
        s=patch(src)
        self.assertLess(s.index('auto battleBytes'),s.index(ACTION))
        accepted='std::ofstream receipt(checkpoint049 / "accepted.txt");'
        historical='std::ofstream receipt(checkpoint049 / (stagePrefix + "receipt.txt"));'
        self.assertEqual(s.count(accepted),1)
        self.assertEqual(s.count(historical),1)
        self.assertLess(s.index(historical),s.index(ACTION))
        self.assertGreater(s.index(accepted),s.index(ACTION))
        self.assertIn('reader.iser & independent;',s)
    def test_complete_bonus_types(self):
        src=FUNCTION+'\n'+ACTION+'\n}\n'
        s=patch_library(LIB_ANCHOR)
        for header in ('BonusParameters.h','Propagators.h','Updaters.h'):
            self.assertIn('#include "../bonuses/'+header+'"',s)
    def test_library_boundary(self):
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        lib=patch_library(LIB_ANCHOR)
        self.assertIn('checkpoint049SerializeBattle(*battle)',server)
        self.assertNotIn('mem.oser & *battle',server)
        self.assertIn('DLL_LINKAGE std::vector<std::byte> checkpoint049SerializeBattle(const BattleInfo & battle)',lib)
        self.assertIn('mem.oser & battle;',lib)
    def test_dynamic_unit_capture(self):
        lib=patch_library(LIB_ANCHOR)
        for token in ('stack->acquireState()', 'copy->save()', 'copy->load(restored[i].second)', 'reader.iser & restored', 'layout.warMachines[side]'):
            self.assertIn(token,lib)
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        self.assertIn('writeBlob("units.bin", unitBytes)',server)
    def test_shadow_isolation(self):
        lib=patch_library(LIB_ANCHOR)
        for token in ('CGameState shadow;', 'reader.iser.cb = &shadow;', 'shadow.currentBattles.push_back', 'copy->localInit()', 'unit->load(states[i].second)'):
            self.assertIn(token,lib)
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        self.assertIn('049 original changed after shadow restore',server)
    def test_shadow_stage_diagnostics(self):
        lib=patch_library(LIB_ANCHOR)
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        for stage in ('after_world_save','after_world_construct','after_world_load','after_battle_decode','after_local_init','after_unit_load','before_destroy'):
            self.assertIn('inspectOriginal("'+stage+'")',lib)
        for stage in ('baseline','after_destroy'):
            self.assertIn('inspectOriginal("'+stage+'")',server)
        self.assertIn('shadow-stages.txt',server)
        self.assertIn('if(originalChanged)',server)
    def test_derived_checks_use_detached_states(self):
        lib=patch_library(LIB_ANCHOR)
        self.assertIn('const auto a = stack->acquireState();',lib)
        self.assertIn('checkpoint049DerivedProof(*copy) != expectedDerived',lib)
        self.assertNotIn('const auto & a = battle.stacks.at(i);',lib)
        self.assertIn('inspectOriginal("after_derived_checks")',lib)
        self.assertIn('049 shadow changed during detached stat checks',lib)
    def test_historical_restore(self):
        lib=patch_library(LIB_ANCHOR)
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        for token in ('historicalWorld ? *historicalWorld : world.saveToMemory()', 'GameRandomizer shadowRng(shadow)', 'proof != expectedProof', 'checkpoint049DerivedProof(*copy) != expectedDerived'):
            self.assertIn(token,lib)
        for token in ('sources = {32, 1, 33}', 'readBlob("world.bin")', 'readBlob("randomizer.bin")', 'readText("derived.txt")', 'oldUnits == unitBytes', 'HISTORY_MATCH'):
            self.assertIn(token,server)
    def test_historical_action_execution(self):
        src=FUNCTION+'\n'+ACTION+'\n}\n'
        server=patch(src)
        lib=patch_library(LIB_ANCHOR)
        self.assertIn('Checkpoint049LocalServer localServer(shadowWorld)',server)
        self.assertIn('handler.battles->actionsProcessor->makePlayerBattleAction',server)
        self.assertIn('world.apply(pack); ++applied;',server)
        self.assertIn('throw std::runtime_error("049 unexpected network send")',server)
        self.assertIn('postUnits == readBlob("post-units.bin")',server)
        self.assertGreater(server.index('writeBlob("post-units.bin", checkpoint049SerializeUnits(*battle, postProof))'),server.index(ACTION))
        self.assertIn('execute(shadow, shadowRng);',lib)
    def test_scoped_recording(self):
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        lib=patch_library(LIB_ANCHOR)
        self.assertIn('Checkpoint049LogScope logScope(shadowLog.c_str());',server)
        self.assertIn('~Checkpoint049LogScope() { checkpoint049SetTrainingLog(previous); }',server)
        self.assertIn('thread_local const char * checkpoint049LogPath',lib)
        self.assertIn('std::getenv("VCMI_TRAIN_LOG")',lib)
    def test_native_flow_after_resolution(self):
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        check=server.index('if(!(sameBattle && sameUnits && sameRng))')
        flow=server.index('handler.battles->flowProcessor->onActionMade')
        self.assertLess(check,flow)
        self.assertLess(server.index('inspectOriginal("after_shadow_resolution")'),flow)
        self.assertGreater(server.index('writeBlob((stagePrefix + "next-units.bin")'),flow)
        self.assertIn('049 unsupported terminal/tactics flow',server)
    def test_alternative_fresh_restore_and_flow(self):
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        loop=server.index('for(unsigned variant = 0; variant < 3; ++variant)')
        restore=server.index('const auto restoredWorld = checkpoint049VerifyShadow')
        self.assertLess(loop,restore)
        self.assertIn('alternative ? BattleAction::makeDefend(activeStack) : recorded.second',server)
        self.assertIn('makePlayerBattleAction(*restoredBattle, recorded.first, selected)',server)
        self.assertIn('onActionMade(*restoredBattle, selected, true)',server)
        self.assertIn('049 alternative did not change unit state',server)
        self.assertIn('if(!alternative)',server)
    def test_chain_same_handler(self):
        server=patch(FUNCTION+'\n'+ACTION+'\n}\n')
        loop=server.index('for(unsigned step = 2; step <= 4; ++step)')
        end=server.index('const auto restoredWorld = checkpoint049VerifyShadow')
        self.assertLess(loop,end)
        segment=server[loop:end]
        self.assertNotIn('CGameHandler handler',segment)
        self.assertNotIn('checkpoint049VerifyShadow',segment)
        self.assertIn('source == 1 && step == 2',segment)
        self.assertIn('makePlayerBattleAction(*restoredBattle, owner, chosen)',segment)
        self.assertIn('onActionMade(*restoredBattle, chosen, true)',segment)
        self.assertIn('Checkpoint049LogScope continuationLog',segment)
        self.assertIn('inspectOriginal(("after_continuation_"',segment)
    def test_library_repatch(self):
        with self.assertRaises(ValueError):patch_library(patch_library(LIB_ANCHOR))
    def test_library_missing(self):
        with self.assertRaises(ValueError):patch_library('')
    def test_missing(self):
        with self.assertRaises(ValueError):patch(FUNCTION+'\n}')
    def test_duplicate(self):
        with self.assertRaises(ValueError):patch(FUNCTION+'\n'+ACTION+'\n'+ACTION)
    def test_repatch(self):
        with self.assertRaises(ValueError):patch(patch(FUNCTION+'\n'+ACTION+'\n}'))
if __name__=='__main__':unittest.main()
