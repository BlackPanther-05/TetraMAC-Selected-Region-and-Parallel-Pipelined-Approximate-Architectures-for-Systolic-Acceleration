"""CPU regression of control policy and RTL-backed products; no ML GPU claims."""
import csv
import contextlib
import io
import json
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest
import numpy as np
import torch
from Applications import run_multiplier_applications as run
from Applications import multiplier_application_backend as rtl

class TerminalReportingTests(unittest.TestCase):
 def test_percent_and_invalid_values(self):
  self.assertEqual(run.percent(.92345),'92.34%')
  for value in (None,float('nan'),float('inf'),''):
   self.assertEqual(run.percent(value),'N/A')
  self.assertEqual(run.percent(0),'0.00%')
 def test_table_covers_success_failure_and_missing_accuracy(self):
  rows=[dict(design='base',numeric_mode='fp32',status='completed',
   reference_search_accuracy=.95,reference_heldout_accuracy=.94,
   all_layers_accuracy=.93,selected_search_accuracy=.95,heldout_accuracy=.94,
   heldout_relative_drop=0,selected_layers=3,total_layers=4,heldout_feasible=True),
   dict(design='proposed',numeric_mode='fp8',status='FAILED'),
   dict(design='four-regions',numeric_mode='fp32',status='completed',
    selected_layers=2,total_layers=4,heldout_accuracy=None,heldout_feasible=False)]
  output=io.StringIO()
  with contextlib.redirect_stdout(output):run.print_application_summary('lenet',rows)
  text=output.getvalue()
  for expected in ('APPLICATION SUMMARY: lenet','94.00%','93.00%','3/4','PASS','FAIL','FAILED','N/A','search split'):
   self.assertIn(expected,text)
  self.assertNotIn('bert',text)
 def test_accuracy_line_reports_failure_without_fabricating_accuracy(self):
  output=io.StringIO()
  with contextlib.redirect_stdout(output):
   run.print_accuracy('candidate',{'accuracy':None,'failure':'nonfinite_logits','samples_checked':16})
  self.assertIn('N/A',output.getvalue());self.assertIn('nonfinite_logits',output.getvalue())
  self.assertIn('samples=16',output.getvalue())

class SearchTests(unittest.TestCase):
 def args(self,**kw):
  a=dict(max_evals=32,max_seconds=0.,max_accuracy_drop=.02,all_layer_max_drop=0.,population=8,generations=8,patience=3)
  a.update(kw);return SimpleNamespace(**a)
 def test_no_degradation_evaluates_all_on_once(self):
  calls=[]
  def evaluate(g):calls.append(g);return {'accuracy':.9}
  selected,archive,status=run.search_layers(4,.9,evaluate,self.args())
  self.assertEqual(calls,[(1,1,1,1)]);self.assertEqual(selected['approximate_layers'],4)
  self.assertEqual(status['stop_reason'],'all_layers_no_degradation');self.assertEqual(status['generations_completed'],0)
 def test_small_degradation_runs_nsga_even_if_within_budget(self):
  calls=[];random.seed(9);torch.manual_seed(9)
  def evaluate(g):calls.append(g);return {'accuracy':.9-.005*sum(g)/4}
  selected,archive,status=run.search_layers(4,.9,evaluate,self.args())
  self.assertGreater(len(calls),1);self.assertFalse(status['all_layers_early_stop'])
  self.assertNotEqual(status['stop_reason'],'all_layers_no_degradation');self.assertTrue(selected['feasible'])
 def test_nonfinite_all_layers_has_exact_fallback(self):
  def evaluate(g):return {'accuracy':None if any(g) else .9}
  selected,archive,status=run.search_layers(3,.9,evaluate,self.args())
  self.assertEqual(selected['genes'],[0,0,0]);self.assertFalse(status['all_layers_early_stop'])
 def test_time_budget_preserves_exact_fallback(self):
  def evaluate(g):return {'accuracy':.1 if any(g) else .9}
  selected,archive,status=run.search_layers(4,.9,evaluate,self.args(max_seconds=1e-8))
  self.assertEqual(selected['approximate_layers'],0);self.assertEqual(status['stop_reason'],'evaluation_or_time_budget')
 def test_below_one_percent_skips_search(self):
  calls=[]
  def evaluate(g):calls.append(g);return {'accuracy':.9*(1-.009)}
  selected,archive,status=run.search_layers(4,.9,evaluate,self.args(all_layer_max_drop=.01,worst_case_accuracy_drop=.03))
  self.assertEqual(calls,[(1,1,1,1)]);self.assertTrue(status['all_layers_early_stop'])
  self.assertEqual(status['stop_reason'],'all_layers_below_early_stop_threshold')
 def test_one_percent_boundary_and_accuracy_tiers(self):
  self.assertFalse(run.early_stop(.01,.01));self.assertTrue(run.early_stop(.00999,.01))
  self.assertEqual(run.accuracy_tier(.02,.02,.03),'preferred')
  self.assertEqual(run.accuracy_tier(.03,.02,.03),'worst_case')
  self.assertEqual(run.accuracy_tier(.03001,.02,.03),'rejected')
 def test_preferred_candidate_beats_higher_coverage_worst_case(self):
  def evaluate(g):return {'accuracy':1. if not any(g) else (.975 if all(g) else .985)}
  selected,archive,status=run.search_layers(2,1.,evaluate,self.args(all_layer_max_drop=.01,worst_case_accuracy_drop=.03))
  self.assertEqual(selected['approximate_layers'],1);self.assertEqual(selected['accuracy_tier'],'preferred')
 def test_worst_case_fallback_and_hard_rejection(self):
  for accuracy,expected_layers,tier in [(.975,2,'worst_case'),(.965,0,'preferred')]:
   with self.subTest(accuracy=accuracy):
    def evaluate(g):return {'accuracy':accuracy if any(g) else 1.}
    selected,archive,status=run.search_layers(2,1.,evaluate,self.args(all_layer_max_drop=.01,worst_case_accuracy_drop=.03))
    self.assertEqual(selected['approximate_layers'],expected_layers);self.assertEqual(selected['accuracy_tier'],tier)
 def test_csv_consolidates_stages_and_keeps_other_jobs(self):
  with tempfile.TemporaryDirectory() as out:
   p=Path(out)/'comparison.csv'
   run.update_summary(p,{'job':'a','status':'running'})
   run.update_summary(p,{'job':'b','status':'completed','accuracy':1})
   run.update_summary(p,{'job':'a','status':'completed','accuracy':.9})
   with p.open() as stream:rows=list(csv.DictReader(stream))
   self.assertEqual(len(rows),2)
   self.assertEqual({r['status'] for r in rows},{'completed'})
 def test_preload_subset_preserves_order(self):
  data=torch.arange(30,dtype=torch.float32).reshape(10,3);labels=torch.arange(10)
  dataset=torch.utils.data.Subset(torch.utils.data.TensorDataset(data,labels),[7,2,9])
  cached=run.preload_dataset(dataset)
  for i in range(3):
   torch.testing.assert_close(cached[i][0],dataset[i][0]);torch.testing.assert_close(cached[i][1],dataset[i][1])

 def test_requested_designs_only(self):
  self.assertEqual(set(rtl.DESIGNS),{'base','ampps','pctm','opact','scaletrim','proposed','four-regions','four-computation-pipeline'})

class ArithmeticTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):torch.set_num_threads(1)
 def test_prepared_tables_and_fp32_ports(self):
  for d in rtl.DESIGNS:
   with self.subTest(design=d):
    self.assertTrue(rtl.valid_entry(rtl.CACHE,d),'Run preparation first')
    p=rtl.CACHE/d;pairs=np.load(p/'pairs32.npy');expected=np.load(p/'fp32_bits.npy')
    for lane in range(4 if d=='four-computation-pipeline' else 1):
     observed=rtl.fp32_bits(torch.from_numpy(pairs[:,0].astype(np.int64)),torch.from_numpy(pairs[:,1].astype(np.int64)),d,torch.tensor(lane)).numpy()
     np.testing.assert_array_equal(observed,expected[:,lane])
    for mode in ('uint8','int8','fixed8','fp8'):
     self.assertEqual(np.load(p/f'{mode}_bits.npy').shape,(65536,4))
 def test_fp8_output_decode_matches_independent_format_reference(self):
  from Multiplier.format_reference import numeric
  codes=np.arange(256,dtype=np.uint32)
  expected=np.array([numeric(int(code),4,3,True) for code in codes],dtype=np.float32)
  np.testing.assert_array_equal(rtl.decode(codes,'fp8'),expected)

 def test_new_fp32_models_trace_as_full_graphs(self):
  a=torch.tensor([0,0x3f800000,0x00000001,0x7f800000,0x3fa12345],dtype=torch.int64)
  b=torch.tensor([0x7f800000,0x3f800000,0x00800000,0,0xbf765432],dtype=torch.int64)
  for region in [None,torch.tensor(0),torch.tensor(3)]:
   traced=torch.compile(rtl.modern_fp32_bits,backend='eager',fullgraph=True,dynamic=True)
   torch.testing.assert_close(traced(a,b,region),rtl.modern_fp32_bits(a,b,region))

 def test_all_design_format_matmul_with_odd_tiles_and_batching(self):
  rng=torch.Generator().manual_seed(42)
  a=torch.randn(2,5,7,generator=rng);b=torch.randn(1,7,9,generator=rng)
  for d in rtl.DESIGNS:
   for mode in rtl.MODES:
    with self.subTest(design=d,mode=mode):
     be=rtl.ProductBackend(d,mode,'cpu',chunk=3,compile_products=False,tile_group=2,row_group=1,verify_backend=False)
     actual=be.matmul(a,b);aq,sa,oa=be.encode(a);bq,sb,ob=be.encode(b)
     expected=torch.zeros(2,5,9)
     bits=None if mode=='fp32' else np.load(rtl.CACHE/d/f'{mode}_bits.npy')
     for batch in range(2):
      for row in range(5):
       for col in range(9):
        lane=2*(row%2)+col%2 if d=='four-computation-pipeline' else 0
        values=[]
        for k in range(7):
         x,y=int(aq[batch,row,k]),int(bq[0,k,col])
         if mode=='fp32':raw=int(rtl.fp32_bits(torch.tensor(x),torch.tensor(y),d,torch.tensor(lane)));value=np.array(raw,dtype=np.uint32).view(np.float32).item()
         else:value=float(rtl.decode(np.array([bits[x*256+y,lane]],dtype=np.uint32),mode)[0])
         values.append(value)
        # Match the documented K-chunk FP32 addition order, independently
        # of the backend's row/column grouping and lane-region broadcasts.
        acc=torch.tensor(0.,dtype=torch.float32)
        for start in range(0,7,3):acc+=torch.tensor(values[start:start+3]).sum()
        expected[batch,row,col]=acc*sa*sb
     if mode=='uint8':
      expected+=sa*ob*aq.float().sum(-1,keepdim=True)
      expected+=sb*oa*bq.float().sum(-2,keepdim=True)
      expected+=7*oa*ob
     torch.testing.assert_close(actual,expected,rtol=1e-5,atol=1e-5,equal_nan=True)

if __name__=='__main__':unittest.main()
