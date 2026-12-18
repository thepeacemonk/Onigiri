"""Isolated Windows-oriented regressions; no QApplication or live Anki."""
import ast,importlib.util,json,os,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1]

def fns(file,names,env,root=ROOT):
 tree=ast.parse((root/file).read_text());nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
 assert set(n.name for n in nodes)==set(names)
 tree=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),*nodes],type_ignores=[]))
 exec(compile(tree,file,'exec'),env);return env

class WindowsP1(unittest.TestCase):
 def height_env(self):
  cfg={'hideNativeHeaderAndBottomBar':True};mw=types.SimpleNamespace(state='review');native=[]
  class Web:
   def __init__(self):
    self.mw=mw;self.height=72;self.animation=types.SimpleNamespace(stop=Mock())
   def animate_height(self,height):native.append(height);self.height=height
   def setFixedHeight(self,height):self.height=height
   def updateGeometry(self):pass
  toolbar=types.ModuleType('aqt.toolbar');toolbar.BottomWebView=Web
  modules=patch.dict(sys.modules,{'aqt':types.ModuleType('aqt'),'aqt.toolbar':toolbar});modules.start();self.addCleanup(modules.stop)
  env={'config':types.SimpleNamespace(get_config_readonly=lambda:cfg),'_reviewer_bottom_bar_height_px':lambda _:72}
  fns('rendering/patcher.py',{'install_reviewer_bottom_bar_height_guard','_stop_bottom_web_height_animation'},env)
  env['install_reviewer_bottom_bar_height_guard']();return Web,mw,cfg,native,env

 def test_windows_native_hide_timer_does_not_collapse_focus_controls(self):
  Web,mw,cfg,native,env=self.height_env();web=Web();web.animate_height(1)
  self.assertEqual(web.height,72);self.assertFalse(web.hidden);self.assertEqual(native,[])

 def test_preconnected_native_hide_timer_uses_guarded_animation(self):
  Web,mw,cfg,native,env=self.height_env()
  import sysconfig
  source=Path(sysconfig.get_paths()['purelib'])/'aqt/toolbar.py'
  if not source.exists():self.skipTest('Anki source is not installed in this interpreter')
  tree=ast.parse(source.read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BottomWebView')
  methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in {'hide','hide_if_allowed'}]
  class Parent:
   def hide(self):self.hidden=True
  mini=ast.ClassDef(name='NativeHide',bases=[ast.Name(id='Parent',ctx=ast.Load())],keywords=[],body=methods,decorator_list=[])
  module=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),mini],type_ignores=[]))
  native_env={'Parent':Parent,'HideMode':types.SimpleNamespace(FULLSCREEN=0)};exec(compile(module,'native-toolbar-hide','exec'),native_env)
  web=Web();mw.pm=types.SimpleNamespace(hide_bottom_bar=lambda:True,bottom_bar_hide_mode=lambda:1)
  Native=native_env['NativeHide']
  class BoundNative(Native):pass
  target=BoundNative();target.mw=mw;target.animate_height=web.animate_height
  # Models the bound slot captured by QTimer before Onigiri patches the class.
  preconnected=target.hide_if_allowed;preconnected();self.assertEqual(web.height,72)

 def test_delayed_webengine_reflow_cannot_overwrite_focus_height(self):
  Web,mw,cfg,native,env=self.height_env();web=Web()
  for height in (1,0,22,400,None):web.animate_height(height);self.assertEqual(web.height,72)

 def test_zen_stays_zero_after_native_show_callback(self):
  Web,mw,cfg,native,env=self.height_env();cfg['maxHide']=True;web=Web();web.animate_height(72)
  self.assertEqual(web.height,0);self.assertTrue(web.hidden)

 def test_native_animation_outside_focus_is_preserved(self):
  Web,mw,cfg,native,env=self.height_env();cfg['hideNativeHeaderAndBottomBar']=False;web=Web();web.animate_height(1)
  self.assertEqual(native,[1]);self.assertEqual(web.height,1)

 def test_native_animation_outside_review_is_preserved(self):
  Web,mw,cfg,native,env=self.height_env();mw.state='deckBrowser';web=Web();web.animate_height(45)
  self.assertEqual(native,[45])

 def test_guard_is_installed_once(self):
  Web,mw,cfg,native,env=self.height_env();before=Web.animate_height;env['install_reviewer_bottom_bar_height_guard']();self.assertIs(before,Web.animate_height)

 def test_unreadable_config_preserves_native_height_behavior(self):
  Web,mw,cfg,native,env=self.height_env();env['config'].get_config_readonly=lambda:(_ for _ in ()).throw(ValueError('broken settings'))
  web=Web();web.animate_height(45);self.assertEqual(native,[45])

 def test_pending_native_animation_is_stopped(self):
  Web,mw,cfg,native,env=self.height_env();web=Web();web.animate_height(1);web.animation.stop.assert_called_once()

 def test_deleted_animation_does_not_break_bar(self):
  Web,mw,cfg,native,env=self.height_env();web=Web();web.animation.stop.side_effect=RuntimeError('deleted Qt wrapper');web.animate_height(1);self.assertEqual(web.height,72)

 def test_explicit_hide_is_set_while_parent_is_hidden(self):
  web=types.SimpleNamespace(isVisible=lambda:False,isHidden=lambda:False,setVisible=Mock())
  env={'mw':types.SimpleNamespace(isVisible=lambda:True)};fns('rendering/patcher.py',{'_set_web_visible'},env)
  env['_set_web_visible'](web,False);web.setVisible.assert_called_once_with(False)

 def test_duplicate_explicit_visibility_does_no_extra_work(self):
  for visible in (True,False):
   web=types.SimpleNamespace(isHidden=lambda:not visible,setVisible=Mock());env={};fns('rendering/patcher.py',{'_set_web_visible'},env)
   env['_set_web_visible'](web,visible);web.setVisible.assert_not_called()

 def fallback_env(self):
  class DeckBrowser:pass
  mw=types.SimpleNamespace(col=object(),state='deckBrowser',toolbar=types.SimpleNamespace(web='top'),bottomWeb='bottom')
  db=DeckBrowser();db.mw=mw;mw.deckBrowser=db
  calls=[];error=[True];cfg={'theme':'keep','layout':{'keep':True}}
  def custom(*a,**kw):
   calls.append('custom')
   if error[0]:raise ValueError('synthetic optional dashboard failure')
   return 'custom page'
  def native(db,**kw):calls.append(('native',kw));return 'native page'
  env={'__package__':'p1fixture','mw':mw,'config':types.SimpleNamespace(get_config_readonly=lambda:cfg),
       '_things_theme_selected':lambda *_:False,'_shima_theme_selected':lambda *_:False,
       '_close_things_inline_embeds':Mock(),'_anki_render_page':native,
       'onigiri_renderer':types.SimpleNamespace(render_onigiri_deck_browser=custom),
       'patcher':types.SimpleNamespace(_set_web_visible=lambda web,v:calls.append((web,v)),_update_toolbar_visibility=Mock(),_onigiri_render_deck_node=lambda *_:'custom row'),
       '_anki_render_deck_node':lambda *_:'native row','DeckBrowser':DeckBrowser,'Reviewer':type('Reviewer',(),{}),
       'Overview':type('Overview',(),{}),'Toolbar':type('Toolbar',(),{}),'BottomBar':type('BottomBar',(),{})}
  ready=types.ModuleType('p1fixture.study_tools');ready.ready_to_go=types.SimpleNamespace(restore_internal_cards=lambda *_:None)
  modules=patch.dict(sys.modules,{'p1fixture':types.ModuleType('p1fixture'),'p1fixture.study_tools':ready});modules.start();self.addCleanup(modules.stop)
  fns('__init__.py',{'_render_selected_deck_browser','_render_selected_deck_node','inject_menu_files','on_things_deck_browser_will_render_content','on_deck_browser_did_render'},env)
  return env,db,calls,error,cfg

 def test_optional_dashboard_failure_recovers_native_list(self):
  env,db,calls,error,cfg=self.fallback_env()
  with patch('traceback.print_exc'):result=env['_render_selected_deck_browser'](db,reuse=True)
  self.assertEqual(result,'native page');self.assertTrue(db._onigiri_native_fallback)
  self.assertIn(('native',{'reuse':False}),calls);self.assertIn(('top',True),calls);self.assertEqual(cfg,{'theme':'keep','layout':{'keep':True}})

 def test_native_rows_do_not_depend_on_failed_dashboard_engine(self):
  env,db,calls,error,cfg=self.fallback_env();db._onigiri_native_fallback=True
  self.assertEqual(env['_render_selected_deck_node'](db,None,None),'native row')

 def test_native_fallback_gets_no_onigiri_css_or_scripts(self):
  env,db,calls,error,cfg=self.fallback_env();db._onigiri_native_fallback=True;content=types.SimpleNamespace(head='original',body='original')
  env['inject_menu_files'](content,db);self.assertEqual(content.head,'original');self.assertEqual(content.body,'original')

 def test_fallback_does_not_reapply_broken_kome_content(self):
  env,db,calls,error,cfg=self.fallback_env();db._onigiri_native_fallback=True
  env['_things_theme_selected']=lambda: self.fail('must not load optional Kome')
  env['on_things_deck_browser_will_render_content'](db,object())

 def test_later_refreshes_keep_native_renderer_until_profile_reopen(self):
  env,db,calls,error,cfg=self.fallback_env()
  with patch('traceback.print_exc'):env['_render_selected_deck_browser'](db)
  env['on_deck_browser_did_render'](db);error[0]=False
  self.assertEqual(env['_render_selected_deck_browser'](db),'native page')
  self.assertTrue(db._onigiri_native_fallback);self.assertEqual(calls.count('custom'),1)
  self.assertEqual(cfg,{'theme':'keep','layout':{'keep':True}})

 def test_async_native_refreshes_remain_isolated(self):
  env,db,calls,error,cfg=self.fallback_env()
  with patch('traceback.print_exc'):env['_render_selected_deck_browser'](db)
  self.assertEqual(env['_render_selected_deck_browser'](db),'native page')
  self.assertTrue(db._onigiri_native_fallback);self.assertEqual(calls.count('custom'),1)

 def test_profile_change_does_not_wait_for_old_pending_render(self):
  env,db,calls,error,cfg=self.fallback_env()
  with patch('traceback.print_exc'):env['_render_selected_deck_browser'](db)
  db.mw.col=object();error[0]=False;self.assertEqual(env['_render_selected_deck_browser'](db),'custom page')

 def test_native_fallback_can_render_with_unreadable_config(self):
  env,db,calls,error,cfg=self.fallback_env();db._onigiri_native_fallback=True
  env['config'].get_config_readonly=lambda:(_ for _ in ()).throw(ValueError('invalid settings'))
  content=types.SimpleNamespace(head='native');env['inject_menu_files'](content,db)
  self.assertEqual(content.head,'native')
  BottomToolbar=type('BottomToolbar',(),{});env['inject_menu_files'](content,BottomToolbar())

 def test_closed_collection_does_not_render_a_fallback(self):
  env,db,calls,error,cfg=self.fallback_env();db.mw.col=None
  with self.assertRaises(ValueError):env['_render_selected_deck_browser'](db)
  self.assertFalse(any(isinstance(c,tuple) and c[0]=='native' for c in calls))

 def test_async_native_completion_keeps_toolbar_policy(self):
  env,db,calls,error,cfg=self.fallback_env();db._onigiri_native_fallback=True
  env['on_deck_browser_did_render'](db);env['patcher']._update_toolbar_visibility.assert_called_once_with('deckBrowser','deckBrowser')

 def test_state_change_cannot_hide_native_fallback_controls(self):
  top,bottom=object(),object();calls=[]
  mw=types.SimpleNamespace(deckBrowser=types.SimpleNamespace(_onigiri_native_fallback=True),toolbar=types.SimpleNamespace(web=top),bottomWeb=bottom)
  env={'mw':mw,'restore_bottom_web_height':Mock(),'_set_web_visible':lambda w,v:calls.append((w,v))}
  fns('rendering/patcher.py',{'_update_toolbar_visibility'},env);env['_update_toolbar_visibility']('deckBrowser','review')
  self.assertEqual(calls,[(top,True),(bottom,True)]);env['restore_bottom_web_height'].assert_called_once()

 def diagnostics(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  pkg=types.ModuleType('diagfixture');pkg.__path__=[]
  cfg=types.ModuleType('diagfixture.config');cfg.get_config_readonly=lambda:{'hideNativeHeaderAndBottomBar':True,'maxHide':False}
  anki=types.ModuleType('anki');anki.version='26.09.4'
  qt=types.ModuleType('aqt.qt');qt.QT_VERSION_STR='6.11.2';qt.PYQT_VERSION_STR='6.11.0'
  modules=patch.dict(sys.modules,{'diagfixture':pkg,'diagfixture.config':cfg,'anki':anki,'aqt':types.ModuleType('aqt'),'aqt.qt':qt});modules.start();self.addCleanup(modules.stop)
  spec=importlib.util.spec_from_file_location('diagfixture.diag',ROOT/'core/webengine_diagnostics.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod._ROOT=Path(self.temp.name)
  (mod._ROOT/'manifest.json').write_text('{"version":"2.0.4-Tamago"}')
  return mod

 def test_diagnostics_normal_exit_does_not_create_a_log(self):
  mod=self.diagnostics();mod._record(object(),'main',types.SimpleNamespace(value=0,name='NormalTerminationStatus'),0)
  self.assertFalse((mod._ROOT/'user_files').exists())

 def test_windows_renderer_exit_records_only_technical_fields(self):
  mod=self.diagnostics();mw=types.SimpleNamespace(state='review',profile_name='SECRET_PROFILE',card='SECRET_CARD')
  with patch.object(mod.sys,'platform','win32'):mod._record(mw,'main',types.SimpleNamespace(value=2,name='CrashedTerminationStatus'),-1073741819)
  text=(mod._ROOT/'user_files/diagnostics/webengine.log').read_text();data=json.loads(text)
  self.assertEqual(data['onigiri'],'2.0.4-Tamago');self.assertEqual(data['platform'],'win32');self.assertEqual(data['exit_code'],-1073741819);self.assertNotIn('SECRET',text)

 def test_renderer_diagnostics_rotate_and_preserve_latest_failure(self):
  mod=self.diagnostics();mod._MAX_LOG_BYTES=1
  for _ in range(3):mod._record(types.SimpleNamespace(state='review'),'bottom',types.SimpleNamespace(value=2,name='CrashedTerminationStatus'),7)
  logs=list((mod._ROOT/'user_files/diagnostics').iterdir());self.assertEqual(len(logs),2)
  self.assertEqual(len((mod._ROOT/'user_files/diagnostics/webengine.log').read_text().splitlines()),1)

 def test_renderer_diagnostics_are_connected_once_per_page(self):
  mod=self.diagnostics();signal=types.SimpleNamespace(connect=Mock());page=types.SimpleNamespace(renderProcessTerminated=signal)
  web=types.SimpleNamespace(page=lambda:page);mw=types.SimpleNamespace(web=web,toolbar=types.SimpleNamespace(web=web),bottomWeb=web)
  mod.install(mw);mod.install(mw);self.assertEqual(signal.connect.call_count,1)

 def test_alternate_host_without_webengine_signal_is_supported(self):
  mod=self.diagnostics();mod.install(types.SimpleNamespace(web=types.SimpleNamespace(page=lambda:object())))

 def test_diagnostic_logs_are_excluded_from_ankiweb_sync(self):
  env={};names={'SYNC_MANIFEST','ASSET_DIRS','STUDY_TOOL_DIRS','GAME_FILE_PREFIXES'}
  for node in ast.parse((ROOT/'core/sync.py').read_text()).body:
   if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id in names for t in node.targets):
    exec(compile(ast.Module(body=[node],type_ignores=[]),'sync-constants','exec'),env)
  fns('core/sync.py',{'_file_category'},env)
  self.assertIsNone(env['_file_category']('diagnostics/webengine.log'))
  self.assertIsNone(env['_file_category']('diagnostics/webengine.log.1'))

 def test_diagnostics_still_record_when_optional_settings_are_broken(self):
  mod=self.diagnostics();sys.modules['diagfixture.config'].get_config_readonly=lambda:(_ for _ in ()).throw(ValueError('broken config'))
  mod._record(types.SimpleNamespace(state='review'),'main',types.SimpleNamespace(value=2,name='CrashedTerminationStatus'),7)
  self.assertEqual(json.loads((mod._ROOT/'user_files/diagnostics/webengine.log').read_text())['exit_code'],7)

 def test_height_guard_supports_host_without_native_height_animation(self):
  toolbar=types.ModuleType('aqt.toolbar');toolbar.BottomWebView=type('AlternateBottom',(),{})
  env={};fns('rendering/patcher.py',{'install_reviewer_bottom_bar_height_guard'},env)
  with patch.dict(sys.modules,{'aqt':types.ModuleType('aqt'),'aqt.toolbar':toolbar}):env['install_reviewer_bottom_bar_height_guard']()

 def test_refresh_reconciles_bars_after_native_toolbar_redraw(self):
  calls=[];patcher=types.ModuleType('p1refresh.rendering.patcher')
  patcher.patch_overview=lambda:None;patcher.apply_reviewer_bottom_bar_height=lambda:calls.append('height')
  patcher._update_toolbar_visibility=lambda *_:calls.append('visibility')
  render=types.ModuleType('p1refresh.rendering');render.patcher=patcher
  mw=types.SimpleNamespace(state='review',reviewer=object(),toolbar=types.SimpleNamespace(draw=lambda:calls.append('draw')))
  env={'__package__':'p1refresh.core','mw':mw};fns('core/refresh.py',{'_refresh_visible_surface'},env)
  with patch.dict(sys.modules,{'p1refresh':types.ModuleType('p1refresh'),'p1refresh.rendering':render,'p1refresh.rendering.patcher':patcher}):env['_refresh_visible_surface']()
  self.assertEqual(calls,['height','draw','visibility'])

 def test_mode_change_reconciles_native_bars_without_navigation(self):
  patcher=types.ModuleType('p1mode.rendering.patcher');patcher.apply_synapsepro_sidebar_visibility=Mock();patcher._update_toolbar_visibility=Mock()
  native=types.ModuleType('p1mode.integrations.mac_titlebar');native.apply=Mock()
  render=types.ModuleType('p1mode.rendering');render.patcher=patcher;integration=types.ModuleType('p1mode.integrations');integration.mac_titlebar=native
  modules={'p1mode':types.ModuleType('p1mode'),'p1mode.rendering':render,'p1mode.rendering.patcher':patcher,'p1mode.integrations':integration,'p1mode.integrations.mac_titlebar':native}
  env={'__package__':'p1mode.settings_web','mw':types.SimpleNamespace(state='review')};fns('settings_web/side_effects.py',{'_modes'},env)
  with patch.dict(sys.modules,modules):env['_modes'](types.SimpleNamespace(config={},read=lambda _:False))
  patcher._update_toolbar_visibility.assert_called_once_with('review','review')
