import sys,types,copy,json,tempfile,unittest,ast,importlib.util
from pathlib import Path
from unittest.mock import patch
from datetime import datetime
from dataclasses import dataclass,field
ROOT=Path(__file__).resolve().parents[1]
@dataclass
class Island:
 tiles:dict=field(default_factory=dict)
 materials:dict=field(default_factory=dict)
 hex_coins:int=0
 pending_hex_coins:int=0
 lifetime_reviews:int=0
 updated_at:str=''
class Safety(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=str(Path(self.tmp.name)/'hexagon_land_Test.json');self.timers=[]
  aqt=types.ModuleType('aqt');aqt.mw=types.SimpleNamespace(progress=types.SimpleNamespace(single_shot=lambda ms,cb,*_:self.timers.append(cb)))
  p=patch.dict(sys.modules,{'aqt':aqt});p.start();self.addCleanup(p.stop)
  spec=importlib.util.spec_from_file_location('safety_storage',ROOT/'core/safe_storage.py');self.storage=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.storage);self.storage._is_critical=lambda _:False
  tree=ast.parse((ROOT/'gamification/hexagon_land.py').read_text());cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='HexagonLandManager');save=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='save')
  env={'safe_storage':self.storage,'copy':copy,'datetime':datetime,'HexagonLandState':Island};exec(compile(ast.Module(body=[save],type_ignores=[]),'hex-save','exec'),env)
  self.manager=types.SimpleNamespace(data_path=lambda:self.path,_state_cache=None,_data_path_cache=None)
  self.save=lambda state,immediate=False:env['save'](self.manager,state,immediate)
  self.state=Island(tiles={'0,0':{'terrain':'grass','height':3,'parts':['house'],'spots':{'center':{'item':'tree','growth':4}}}},materials={'wood':99,'crystal':7},hex_coins=5432,pending_hex_coins=21,lifetime_reviews=987)
 def assert_saved(self,state=None):
  from dataclasses import asdict
  self.assertEqual(json.loads(Path(self.path).read_text()),asdict(state or self.state))
 def test_every_island_field_survives_flush(self):
  self.save(self.state);self.storage.flush_pending();self.assert_saved()
 def test_immediate_windows_lock_is_retried_without_losing_island(self):
  real=self.storage.atomic_write_json
  with patch.object(self.storage,'atomic_write_json',return_value=False):self.save(self.state,True)
  self.assertIsNotNone(self.storage.pending_payload(self.path));self.storage.flush_pending();self.assert_saved()
 def test_failed_deferred_write_can_retry(self):
  self.save(self.state)
  with patch.object(self.storage,'atomic_write_json',return_value=False):self.assertFalse(self.storage.flush_pending())
  self.assertTrue(self.storage.flush_pending());self.assert_saved()
 def test_profile_switch_does_not_redirect_old_island(self):
  self.save(self.state);old=self.path;self.path=str(Path(self.tmp.name)/'hexagon_land_Other.json');self.manager._state_cache=Island(hex_coins=1)
  self.storage.flush_pending();self.path=old;self.assert_saved();self.assertFalse((Path(self.tmp.name)/'hexagon_land_Other.json').exists())
 def test_purchase_immediate_save_supersedes_queued_rewards(self):
  self.save(self.state);self.state.hex_coins-=100;self.state.tiles['1,0']={'terrain':'water'};self.save(self.state,True)
  for cb in self.timers:cb()
  self.assert_saved()
 def test_unknown_extension_fields_survive(self):
  self.state._onigiri_extra_fields={'future_inventory':{'shells':14}};self.save(self.state);self.storage.flush_pending()
  self.assertEqual(json.loads(Path(self.path).read_text())['future_inventory'],{'shells':14})
 def test_backup_recovers_truncated_primary(self):
  self.save(self.state,True);Path(self.path).write_text('{truncated')
  data=self.storage.read_json(self.path,default={});self.assertEqual(data['tiles'],self.state.tiles);self.assertEqual(data['hex_coins'],5432)
