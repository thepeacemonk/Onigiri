import ast,unittest,sqlite3,types,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def extract(file,names,env):
 tree=ast.parse((ROOT/file).read_text());nodes=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
 mod=ast.fix_missing_locations(ast.Module(body=[ast.ImportFrom(module='__future__',names=[ast.alias(name='annotations')],level=0),*nodes],type_ignores=[]));exec(compile(mod,file,'exec'),env)
class Progress(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.execute('create table cards(did integer, queue integer, ivl integer)');self.queries=[]
  def all_rows(sql):self.queries.append(sql);return self.db.execute(sql).fetchall()
  self.col=types.SimpleNamespace(db=types.SimpleNamespace(all=all_rows))
  self.env={};extract('rendering/overview_stats.py',{'collect_deck_card_progress'},self.env)
 def add(self,did,learned,total):
  self.db.executemany('insert into cards values(?,?,?)',[(did,2,30)]*learned+[(did,0,0)]*(total-learned))
 def payload(self,progress='query',tree=None):
  def node(did,name,children=()):return types.SimpleNamespace(deck_id=did,name=name,children=children,new_count=0,learn_count=0,review_count=0)
  root=tree or node(0,'',[node(1,'Parent',[node(2,'Biology'),node(3,'Gen Chem'),node(4,'Other')])])
  self.col.sched=types.SimpleNamespace(deck_due_tree=lambda:root);self.col.decks=types.SimpleNamespace(get_current_id=lambda:3,name=lambda did:str(did),get=lambda _: {})
  stats=self.env['collect_deck_card_progress'](self.col) if progress=='query' else progress
  env={'mw':types.SimpleNamespace(col=self.col),'_studied_today_by_deck':lambda:{2:970,3:13},'_deck_card_progress_by_deck':lambda:stats,'_custom_deck_icons':lambda:{},'_is_internal_ready_deck':lambda _:False,'_resolved_deck_icon':lambda *_:None}
  extract('things_theme/__init__.py',{'_full_deck_tree_payload'},env)
  return env['_full_deck_tree_payload']()
 def test_reported_general_chemistry_is_13_of_250_not_daily_100_percent(self):
  self.add(3,13,250);row=next(r for r in self.payload() if r['did']==3)
  self.assertEqual((row['progress_learned'],row['progress_total']),(13,250))
 def test_parent_is_weighted_42_percent_not_biology_97(self):
  for args in [(1,50,100),(2,97,100),(3,13,250),(4,50,50)]:self.add(*args)
  rows=self.payload();parent=rows[0];self.assertEqual((parent['progress_learned'],parent['progress_total']),(210,500))
  self.assertEqual(len(self.queries),1)
 def test_learning_relearning_young_and_mature_match_overview(self):
  self.db.executemany('insert into cards values(?,?,?)',[(1,1,0),(1,3,0),(1,2,3),(1,2,30),(1,0,0)])
  self.assertEqual(self.env['collect_deck_card_progress'](self.col)[1],(4,5))
 def test_suspended_and_buried_do_not_inflate_denominator(self):
  self.add(1,5,10);self.db.executemany('insert into cards values(?,?,?)',[(1,-1,30),(1,-2,30),(1,-3,30)])
  self.assertEqual(self.env['collect_deck_card_progress'](self.col)[1],(5,10))
 def test_current_deck_selection_does_not_change_per_deck_counts(self):
  self.add(2,97,100);self.add(3,13,250);rows=self.payload();self.assertEqual(rows[1]['progress_learned'],97);self.assertEqual(rows[2]['progress_learned'],13)
 def test_no_reviews_today_still_has_real_progress(self):
  self.add(4,50,50);rows=self.payload();self.assertEqual(rows[3]['done'],0);self.assertEqual(rows[3]['progress_learned'],50)
 def test_failed_query_does_not_fabricate_progress_or_drop_rows(self):
  rows=self.payload(None);self.assertEqual(len(rows),4);self.assertNotIn('progress_total',rows[0])
 def test_grandchildren_are_counted_once_even_when_parent_collapsed(self):
  def n(did,kids=()):return types.SimpleNamespace(deck_id=did,name=str(did),children=kids,collapsed=True)
  self.add(1,1,10);self.add(2,2,10);self.add(3,3,10)
  rows=self.payload(tree=n(0,[n(1,[n(2,[n(3)])])]))
  self.assertEqual([(r['progress_learned'],r['progress_total']) for r in rows],[(6,30),(5,20),(3,10)])
 def test_rounding_matches_overview_on_half_ties(self):
  self.add(3,1,40);row=next(r for r in self.payload() if r['did']==3);self.assertEqual(row['progress_percent'],round(1/40*100))
 def test_empty_deck_has_zero_counts(self):
  rows=self.payload();self.assertEqual(rows[0]['progress_total'],0)
if __name__=='__main__':unittest.main(verbosity=2)
