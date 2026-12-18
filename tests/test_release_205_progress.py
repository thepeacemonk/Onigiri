"""Isolated P1 regressions: synthetic state, no Anki/Qt process or real profile."""
import ast, copy, importlib.util, json, os, statistics, sys, tempfile, time, types, unittest
from pathlib import Path
from dataclasses import dataclass, field, asdict
from datetime import datetime
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]

def functions(rel,names,env=None,root=ROOT):
    env={} if env is None else env
    tree=ast.parse((Path(root)/rel).read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(nodes)==len(names),(names,[n.name for n in nodes])
    module=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),*nodes],type_ignores=[]))
    exec(compile(module,rel,'exec'),env);return env

def methods(rel,cls,names,env,root=ROOT):
    tree=ast.parse((Path(root)/rel).read_text())
    body=next(n.body for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls)
    nodes=[n for n in body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(nodes)==len(names)
    mini=ast.ClassDef(name='Harness',bases=[],keywords=[],body=nodes,decorator_list=[])
    module=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),mini],type_ignores=[]))
    exec(compile(module,rel,'exec'),env);return env['Harness']

@dataclass
class Island:
    tiles:dict=field(default_factory=dict)
    today_reviews:int=0
    updated_at:str=''

class Checks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.callbacks=[]
        aqt=types.ModuleType('aqt');aqt.mw=types.SimpleNamespace(progress=types.SimpleNamespace(single_shot=lambda ms,fn,*_: self.callbacks.append(fn)))
        p=patch.dict(sys.modules,{'aqt':aqt});p.start();self.addCleanup(p.stop)
        spec=importlib.util.spec_from_file_location('p1_storage',ROOT/'core/safe_storage.py')
        self.storage=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.storage)
        self.storage._is_critical=lambda _:False
        self.path=str(Path(self.temp.name)/'state.json')

    def test_normal_queue_takes_an_independent_snapshot(self):
        original={'items':[1]};self.storage.schedule_write_json(self.path,original);original['items'].append(2)
        self.assertEqual(self.storage.pending_payload(self.path),{'items':[1]})

    def test_deferred_coalesces_without_serializing_on_answer(self):
        calls=[];state={'count':1}
        for n in range(100):
            state['count']=n
            self.storage.schedule_write_json_factory(self.path,lambda: (calls.append(1) or dict(state)))
        self.assertEqual(calls,[]);self.assertEqual(len(self.callbacks),1)
        self.assertTrue(self.storage.flush_pending());self.assertEqual(calls,[1])
        self.assertEqual(json.loads(Path(self.path).read_text()),{'count':99})

    def test_pending_read_materializes_latest_live_state(self):
        state={'count':1};self.storage.schedule_write_json_factory(self.path,lambda:dict(state));state['count']=2
        self.assertEqual(self.storage.pending_payload(self.path),{'count':2})

    def test_immediate_purchase_supersedes_deferred_review(self):
        self.storage.schedule_write_json_factory(self.path,lambda:{'coins':10})
        self.storage.atomic_write_json(self.path,{'coins':0})
        self.callbacks[0]();self.assertEqual(json.loads(Path(self.path).read_text()),{'coins':0})

    def test_failed_serialization_keeps_retryable_state(self):
        okay=[False]
        def serializer():
            if not okay[0]:raise ValueError('temporary synthetic error')
            return {'kept':True}
        self.storage.schedule_write_json_factory(self.path,serializer)
        self.assertFalse(self.storage.flush_pending());okay[0]=True
        self.assertTrue(self.storage.flush_pending());self.assertEqual(json.loads(Path(self.path).read_text()),{'kept':True})

    def test_failed_write_preserves_deferred_retry(self):
        self.storage.schedule_write_json_factory(self.path,lambda:{'kept':True})
        with patch.object(self.storage,'atomic_write_json',return_value=False):self.assertFalse(self.storage.flush_pending())
        self.assertTrue(self.storage.flush_pending());self.assertEqual(json.loads(Path(self.path).read_text()),{'kept':True})

    def hex_manager(self,root=ROOT):
        env={'datetime':datetime,'safe_storage':self.storage,'copy':copy}
        manager=methods('gamification/hexagon_land.py','HexagonLandManager',{'save'},env,root)()
        manager._state_cache=None;manager.data_path=lambda:self.path
        return manager

    def test_deferred_hex_save_binds_original_profile_state(self):
        manager=self.hex_manager();state=Island(today_reviews=7);manager._state_cache=state
        manager.save(state);manager._state_cache=Island(today_reviews=999)
        self.storage.flush_pending()
        self.assertEqual(json.loads(Path(self.path).read_text())['today_reviews'],7)

    def test_reset_supersedes_deferred_island(self):
        manager=self.hex_manager();old=Island(today_reviews=7);manager._state_cache=old
        manager.save(old);manager.save(Island(),immediate=True)
        self.callbacks[0]();self.assertEqual(json.loads(Path(self.path).read_text())['today_reviews'],0)

    def test_immediate_island_still_writes_now(self):
        self.hex_manager().save(Island(today_reviews=4),immediate=True)
        self.assertEqual(json.loads(Path(self.path).read_text())['today_reviews'],4)

    def test_first_answer_with_hidden_chip_migrates_before_level_overwrite(self):
        manager,state=self.nook_manager()
        manager._add_xp(5,reason='review')
        self.assertEqual(state.level,98);self.assertEqual(state.total_xp,480200*4+5);self.assertEqual(state.taiyaki_coins,3500)
        manager._add_xp(5,reason='review');self.assertEqual(state.total_xp,480200*4+10)

    def nook_manager(self,root=ROOT,multiplier=4):
        state=types.SimpleNamespace(total_xp=480200,level=98,taiyaki_coins=3500,xp_multiplier=None,migrated=True,daily_special={})
        env={'config':types.SimpleNamespace(get_config_readonly=lambda:{'restaurant_level':{'enabled':True},'daily_special':{'enabled':False}}),'tr':lambda key,default='':default,'LevelProgress':lambda **kw:types.SimpleNamespace(**kw)}
        functions('gamification/nook_level.py',{'_curve_loss_recovery'},env,root)
        cls=methods('gamification/nook_level.py','NookLevelManager',{'get_progress','_ensure_progression_curve','_collapse_xp','_add_xp','_xp_for_next'},env,root)
        manager=cls();manager._gamification_manager=types.SimpleNamespace(restaurant_data=state,progression_backups=lambda:iter(()))
        manager._get_gamification_state=lambda:copy.deepcopy(vars(state))
        manager._update_gamification_data=lambda updates,**kw:state.__dict__.update(updates)
        manager._get_difficulty_multiplier=lambda:multiplier
        manager._restaurant_conf_readonly=lambda:{'enabled':True};manager._addon_prefix='/addon';manager._create_level_up_notification=lambda _:[]
        return manager,state

    def test_difficulty_change_before_first_answer_keeps_level(self):
        manager,state=self.nook_manager();state.xp_multiplier=1
        manager._add_xp(5,reason='review');self.assertEqual(state.level,98)

    def navigation(self,root=ROOT):
        class DeckBrowser:pass
        class Overview:pass
        class Reviewer:pass
        calls=[];web=types.SimpleNamespace(eval=lambda _:None)
        def fail():raise FileNotFoundError('synthetic Image Occlusion icon missing')
        mw=types.SimpleNamespace(onAddCard=fail,onBrowse=lambda:calls.append('browse'),progress=types.SimpleNamespace(single_shot=lambda ms,fn,*_:self.callbacks.append(fn)),deckBrowser=types.SimpleNamespace(web=web))
        env={'DeckBrowser':DeckBrowser,'Overview':Overview,'Reviewer':Reviewer,'mw':mw}
        names={'on_webview_js_message'}
        if Path(root)==ROOT:names.add('_dispatch_webview_js_message')
        functions('rendering/patcher.py',names,env,root)
        return env['on_webview_js_message'],DeckBrowser(),calls

    def test_editor_error_does_not_unregister_navigation(self):
        fn,context,calls=self.navigation();hooks=[fn]
        def send(message):
            for callback in list(hooks):
                try:return callback((False,None),message,context)
                except Exception:hooks.remove(callback);raise
        self.assertEqual(send('add'),(True,None));self.assertEqual(len(hooks),1)
        self.assertEqual(send('browse'),(True,None));self.assertEqual(calls,['browse'])
        errors=[]
        with patch('sys.excepthook',side_effect=lambda *args:errors.append(args)):self.callbacks[0]()
        self.assertIsInstance(errors[0][1],FileNotFoundError)

    def test_navigation_survives_unavailable_error_scheduler(self):
        fn,context,calls=self.navigation()
        def fail(*args):raise RuntimeError('scheduler unavailable')
        fn.__globals__['mw'].progress.single_shot=fail
        with patch('traceback.print_exception') as report:
            self.assertEqual(fn((False,None),'add',context),(True,None))
            self.assertEqual(report.call_count,1)
        fn((False,None),'browse',context);self.assertEqual(calls,['browse'])

    def test_already_handled_command_is_not_run_twice(self):
        fn,context,calls=self.navigation();self.assertEqual(fn((True,'kept'),'browse',context),(True,'kept'));self.assertEqual(calls,[])

    def test_review_toolbar_policy_restores_bottom_after_home(self):
        for hide in (False,True):
            for pro in (False,True):
                for zen in (False,True):
                    with self.subTest(hide=hide,pro=pro,zen=zen):
                        top=types.SimpleNamespace(visible=True);bottom=types.SimpleNamespace(visible=True)
                        mw=types.SimpleNamespace(toolbar=types.SimpleNamespace(web=top),bottomWeb=bottom)
                        cfg={'hideNativeHeaderAndBottomBar':hide,'proHide':pro,'maxHide':zen}
                        env={'mw':mw,'config':types.SimpleNamespace(get_config_readonly=lambda:cfg),
                             'apply_synapsepro_sidebar_visibility':lambda _:None,
                             'apply_reviewer_bottom_bar_height':lambda _:None,'restore_bottom_web_height':lambda:None,
                             '_set_web_visible':lambda web,visible:setattr(web,'visible',visible)}
                        functions('rendering/patcher.py',{'_update_toolbar_visibility'},env)
                        env['_update_toolbar_visibility']('deckBrowser','review')
                        env['_update_toolbar_visibility']('review','deckBrowser')
                        self.assertTrue(bottom.visible);self.assertEqual(top.visible,not hide)

    def test_foreign_command_passes_through(self):
        fn,context,calls=self.navigation();self.assertEqual(fn((False,None),'foreign:command',context),(False,None))
