#!/usr/bin/env python3
"""Multiplier-only CUDA application evaluation: all layers first, then NSGA-II.
No MAC, systolic, FPGA, or RISC-V simulation is launched by this program.
"""
import argparse
import csv
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from Applications import multiplier_application_backend as rtl

DEFAULT_OUT=ROOT/'Applications/Multiplier_Results'

def save(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n');temp.replace(path)

def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True,default=str).encode()).hexdigest()

def relative_drop(reference,value):
 if value is None or not math.isfinite(value):return math.inf
 return max(0.,(reference-value)/reference)

def accuracy_tier(drop,preferred,worst):
 if drop<=preferred:return 'preferred'
 if drop<=worst:return 'worst_case'
 return 'rejected'

def early_stop(drop,threshold):
 # A zero threshold retains the explicit no-degradation policy.
 return drop==0 if threshold==0 else drop<threshold

def percent(value):
 try:
  number=float(value)
 except (TypeError,ValueError):return 'N/A'
 return f'{100*number:.2f}%' if math.isfinite(number) else 'N/A'

def print_accuracy(description,result):
 detail=f"samples={result.get('samples',result.get('samples_checked','N/A'))}"
 if result.get('failure'):detail+=f"; {result['failure']}"
 print(f"ACCURACY {description}: {percent(result.get('accuracy'))} ({detail})",flush=True)

def print_application_summary(name,rows):
 """Show only requested jobs completed or resumed in this invocation."""
 print(f'\nAPPLICATION SUMMARY: {name}',flush=True)
 if rows and 'reference_search_accuracy' in rows[0]:
  print(f"Reference: search={percent(rows[0].get('reference_search_accuracy'))}, held-out={percent(rows[0].get('reference_heldout_accuracy'))}",flush=True)
 headers=['Design','Format','All-layer acc.','Selected acc.','Held-out acc.','Rel. drop','Layers','Held-out budget','Accuracy tier','Status']
 table=[]
 for row in rows:
  completed=row.get('status')=='completed'
  feasible=row.get('heldout_feasible')
  budget=('PASS' if feasible else 'FAIL') if completed and feasible is not None else 'N/A'
  layers=f"{row['selected_layers']}/{row['total_layers']}" if completed else 'N/A'
  table.append([str(row.get('design','N/A')),str(row.get('numeric_mode','N/A')),
   percent(row.get('all_layers_accuracy')),percent(row.get('selected_search_accuracy')),
   percent(row.get('heldout_accuracy')),percent(row.get('heldout_relative_drop')),layers,budget,str(row.get('heldout_accuracy_tier','N/A')),str(row.get('status','N/A'))])
 widths=[max(len(header),*(len(row[i]) for row in table)) for i,header in enumerate(headers)] if table else list(map(len,headers))
 def line(values):return ' | '.join(value.ljust(width) for value,width in zip(values,widths))
 print(line(headers));print('-+-'.join('-'*width for width in widths))
 for row in table:print(line(row))
 print('All-layer and selected accuracy use the search split; held-out accuracy uses the separate validation split.\nRel. drop is relative to held-out reference accuracy; N/A means unavailable.\n',flush=True)

class BudgetStop(Exception):pass

def search_layers(n,reference,evaluate_genes,args,cached_genes=()):
 """A strict all-on gate followed by the existing NSGA-II implementation."""
 if n<1 or not math.isfinite(reference) or reference<=0:raise ValueError('Positive reference accuracy and at least one layer are required')
 archive={};started=time.monotonic();all_on=tuple([1]*n);zeros=tuple([0]*n)
 worst=getattr(args,'worst_case_accuracy_drop',args.max_accuracy_drop)
 def _record(key):
  result=evaluate_genes(key);drop=relative_drop(reference,result.get('accuracy'))
  archive[key]=dict(result,genes=list(key),relative_drop=drop if math.isfinite(drop) else None,
   feasible=drop<=worst,preferred_feasible=drop<=args.max_accuracy_drop,
   accuracy_tier=accuracy_tier(drop,args.max_accuracy_drop,worst),approximate_layers=sum(key),total_layers=n)
 def score(genes):
  key=tuple(int(x) for x in genes)
  if key not in archive:
   if archive and (len(archive)>=args.max_evals or (args.max_seconds>0 and time.monotonic()-started>=args.max_seconds)):raise BudgetStop()
   _record(key)
  r=archive[key]
  if r['feasible']:return (1.+r['accuracy'] if r['preferred_feasible'] and sum(key)>0 else r['accuracy']),1-sum(key)/n
  violation=r['relative_drop'] if r['relative_drop'] is not None else 1e6
  return -1-violation,2+violation
 score(all_on)
 all_result=dict(archive[all_on])
 drop=relative_drop(reference,all_result.get('accuracy'))
 status=dict(stop_reason='all_layers_no_degradation' if drop==0 else 'all_layers_below_early_stop_threshold',generations_completed=0,
  all_layers_accuracy=all_result.get('accuracy'),all_layers_relative_drop=drop if math.isfinite(drop) else None,
  all_layers_early_stop=early_stop(drop,args.all_layer_max_drop),objectives=['maximize_accuracy','maximize_approximate_layer_fraction'])
 if not status['all_layers_early_stop']:
  # The exact reference is already evaluated by the caller; do not rerun it.
  _record(zeros)
  for cached_key in cached_genes:
   ck=tuple(int(x) for x in cached_key)
   if len(ck)==n and ck not in archive:_record(ck)
  seed_pool=[all_on,zeros]
  if not all_result['preferred_feasible']:
   if n<=4:
    for off in range(1,n):
     seed_pool.append(tuple([1]*(n-off)+[0]*off))
     seed_pool.append(tuple([0]*off+[1]*(n-off)))
   else:
    steps=max(1,(args.population-2)//3+1)
    lo,hi=max(1,int(round(.18*n))),min(n-1,int(round(.82*n)))
    k_vals=np.unique(np.rint(np.linspace(hi,lo,steps)).astype(int))[::-1]
    for k in k_vals:
     k=int(k);excl=n-k
     l1=max(1,excl//3);l2=max(1,(2*excl)//3)
     seed_pool.append(tuple([1]*k+[0]*excl))
     seed_pool.append(tuple([0]*l1+[1]*k+[0]*(excl-l1)))
     seed_pool.append(tuple([0]*l2+[1]*k+[0]*(excl-l2)))
     seed_pool.append(tuple([0]*excl+[1]*k))
  seen_seeds=set();initial_pop=[]
  for g in seed_pool:
   if g not in seen_seeds:
    seen_seeds.add(g);initial_pop.append(torch.tensor(g,dtype=torch.int16))
    if len(initial_pop)>=args.population:break
  from Applications.multiplier_benchmark import run_nsga
  try:
   run_nsga([1]*n,score,args.population,args.generations,initial_population=initial_pop,
    workers=1,mut_prob=1/max(n,1),patience=args.patience,accuracy_tol=1e-4,latency_rtol=0,status=status)
  except BudgetStop:status['stop_reason']='evaluation_or_time_budget'
 feasible=[r for r in archive.values() if r['feasible']]
 preferred=[r for r in feasible if r['preferred_feasible'] and r['approximate_layers']>0]
 approximate=[r for r in feasible if r['approximate_layers']>0]
 pool=preferred or approximate or feasible
 selected=max(pool,key=lambda r:(r['approximate_layers'],r['accuracy'])) if pool else None
 status['selected_accuracy_tier']=selected['accuracy_tier'] if selected else 'rejected'
 status['evaluations']=len(archive)
 if 'latency_relative_tolerance' in status:status['coverage_relative_tolerance']=status.pop('latency_relative_tolerance')
 return selected,list(archive.values()),status

def update_summary(path,row):
 """Atomic replacement after every useful stage; preserve other jobs."""
 rows=[]
 if path.exists():
  with path.open() as f:rows=list(csv.DictReader(f))
 rows=[r for r in rows if r['job']!=row['job']]+[row]
 fields=list(dict.fromkeys(k for r in rows for k in r))
 temp=path.with_suffix('.tmp')
 with temp.open('w',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows);f.flush();os.fsync(f.fileno())
 temp.replace(path)

def append_candidate(path,row):
 exists=path.exists()
 with path.open('a',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(row))
  if not exists:writer.writeheader()
  writer.writerow(row);f.flush()

def dataset_identity(dataset):
 """Content identity for existing text, torchvision, and tensor datasets."""
 from torch.utils.data import Subset
 if isinstance(dataset,Subset):return {'indices':list(dataset.indices),'dataset':dataset_identity(dataset.dataset)}
 info={'class':dataset.__class__.__name__,'length':len(dataset)}
 for name in ['texts','labels','max_length','_fingerprint']:
  if hasattr(dataset,name):info[name]=getattr(dataset,name)
 for name in ['data','targets','attention_mask','X','y','signals']:
  value=getattr(dataset,name,None)
  if isinstance(value,torch.Tensor):info[name]=hashlib.sha256(value.detach().cpu().contiguous().numpy().tobytes()).hexdigest()
  elif isinstance(value,np.ndarray):info[name]=hashlib.sha256(value.tobytes()).hexdigest()
 if hasattr(dataset,'tensors'):info['tensors']=[hashlib.sha256(t.detach().cpu().contiguous().numpy().tobytes()).hexdigest() for t in dataset.tensors]
 # PTB-XL paths/CSV identities are recorded without hashing every signal twice.
 for name in ['records','records_dir','data_dir','df','files','record_paths']:
  if hasattr(dataset,name):info[name]=str(getattr(dataset,name))
 return info

class PreparedTextDataset(torch.utils.data.Dataset):
 def __init__(self,encoded,labels):
  self.data=encoded['input_ids'];self.attention_mask=encoded['attention_mask'];self.targets=torch.tensor(labels,dtype=torch.long)
 def __len__(self):return len(self.targets)
 def __getitem__(self,i):return {'input_ids':self.data[i],'attention_mask':self.attention_mask[i],'label':self.targets[i]}

def preload_dataset(dataset):
 """Perform tokenization/ECG decoding once, not on every search evaluation."""
 from torch.utils.data import Subset,TensorDataset
 if isinstance(dataset,Subset):
  base=dataset.dataset
  if hasattr(base,'texts') and hasattr(base,'tokenizer'):
   encoded=base.tokenizer([base.texts[i] for i in dataset.indices],truncation=True,padding='max_length',max_length=base.max_length,return_tensors='pt')
   return PreparedTextDataset(encoded,[base.labels[i] for i in dataset.indices])
 if hasattr(dataset,'texts') and hasattr(dataset,'tokenizer'):
  encoded=dataset.tokenizer(list(dataset.texts),truncation=True,padding='max_length',max_length=dataset.max_length,return_tensors='pt')
  return PreparedTextDataset(encoded,list(dataset.labels))
 if isinstance(dataset,TensorDataset):return dataset
 samples=[dataset[i] for i in range(len(dataset))]
 x,y=zip(*samples)
 return TensorDataset(torch.stack(x),torch.stack([torch.as_tensor(v) for v in y]))

def model_digest(model):
 h=hashlib.sha256()
 for name,value in model.state_dict().items():
  h.update(name.encode());h.update(str(value.dtype).encode());h.update(str(tuple(value.shape)).encode())
  h.update(value.detach().cpu().contiguous().numpy().tobytes())
 return h.hexdigest()

from functools import lru_cache

@lru_cache(maxsize=4)
def gpu_batches(dataset,batch_size,device):
 from Applications import run_layer_search as app
 batches=[]
 for batch in app.evaluation_loader(dataset,batch_size,0):
  if isinstance(batch,dict):
   batches.append({k:v.to(device,non_blocking=True) for k,v in batch.items()})
  else:
   x,target=batch
   batches.append((x.to(device,non_blocking=True),target.to(device,non_blocking=True)))
 torch.cuda.synchronize()
 return tuple(batches)

@torch.inference_mode()
def evaluate(model,dataset,name,args,description):
 """CUDA inference with early rejection of nonfinite candidates."""
 from Applications import run_layer_search as app
 from tqdm import tqdm
 loader=app.evaluation_loader(dataset,args.batch_size,args.data_workers) if getattr(args,'no_preload_data',False) else gpu_batches(dataset,args.batch_size,args.device)
 correct=torch.zeros((),device=args.device,dtype=torch.int64);finite=torch.ones((),device=args.device,dtype=torch.bool)
 labels=[];probabilities=[];total=0
 torch.cuda.synchronize();started=time.perf_counter()
 for index,batch in enumerate(tqdm(loader,desc=description,disable=args.hide_progress)):
  if name in ('bert','gpt2'):
   target=batch['label'].to(args.device,non_blocking=True)
   logits=model(input_ids=batch['input_ids'].to(args.device,non_blocking=True),attention_mask=batch['attention_mask'].to(args.device,non_blocking=True)).logits
  else:
   x,target=batch;target=target.to(args.device,non_blocking=True)
   logits=model(x.to(args.device,non_blocking=True));logits=getattr(logits,'logits',logits)
  finite &= torch.isfinite(logits).all()
  if index%args.finite_check_interval==0 and not finite.item():
   result={'accuracy':None,'seconds_per_sample':None,'failure':'nonfinite_logits','samples_checked':total+len(target)}
   print_accuracy(description,result);return result
  if name=='hubert':labels.append(target);probabilities.append(torch.sigmoid(logits))
  else:correct+=(logits.argmax(-1)==target).sum()
  total+=len(target)
 torch.cuda.synchronize()
 if not finite.item():
  result={'accuracy':None,'seconds_per_sample':None,'failure':'nonfinite_logits','samples_checked':total}
  print_accuracy(description,result);return result
 if name=='hubert':
  metrics=app.old.hubert_metrics(torch.cat(labels).cpu().numpy(),torch.cat(probabilities).cpu().numpy())
  accuracy=float(metrics['macro_acc'])/100
  metrics={k:float(v) for k,v in metrics.items() if np.isscalar(v) and np.isfinite(v)}
 else:accuracy=correct.item()/total;metrics={}
 result={'accuracy':accuracy,'seconds_per_sample':(time.perf_counter()-started)/total,'samples':total,'metrics':metrics}
 print_accuracy(description,result);return result

def load_reference(name,args,app,configuration,code_identity):
 model,dataset,checkpoint=app.load_application(name,args)
 if not args.no_preload_data:dataset=preload_dataset(dataset)
 scope=app.LayerScope(model)
 if len(dataset)<2 or not scope.names:raise RuntimeError('Insufficient data or no multiplier sites')
 indices=np.random.default_rng(args.seed).permutation(len(dataset)).tolist();mid=len(indices)//2
 from torch.utils.data import Subset
 search_data,heldout_data=Subset(dataset,indices[:mid]),Subset(dataset,indices[mid:])
 folder=args.out_dir/name;folder.mkdir(parents=True,exist_ok=True)
 inventory={'layers':scope.names,'search_indices':indices[:mid],'heldout_indices':indices[mid:],
  'checkpoint_sha256':rtl.digest(checkpoint),'full_model_weights_sha256':model_digest(model),'dataset':dataset_identity(dataset),
  'metric':'macro binary accuracy at threshold 0.5' if name=='hubert' else 'classification accuracy'}
 settings={k:configuration[k] for k in ['batch_size','device','max_samples','seed','no_preload_data','gpu','torch']}
 reference_signature=fingerprint({'inventory':inventory,'settings':settings,'code':code_identity})
 save(folder/'inventory.json',inventory)
 ref_path=folder/'reference_fp32.json'
 reference=json.loads(ref_path.read_text()) if ref_path.exists() and not args.no_resume else {}
 if reference.get('signature')!=reference_signature:
  with scope.configure(model,[0]*len(scope.names),count=True):ref_search=evaluate(model,search_data,name,args,f'{name} FP32 search reference')
  counts_search={k:v/len(search_data) for k,v in scope.counts.items()}
  with scope.configure(model,[0]*len(scope.names),count=True):ref_heldout=evaluate(model,heldout_data,name,args,f'{name} FP32 held-out reference')
  counts={k:v/len(heldout_data) for k,v in scope.counts.items()}
  reference={'signature':reference_signature,'search':ref_search,'heldout':ref_heldout,'counts':counts,'search_counts':counts_search}
  save(ref_path,reference)
 ref_search,ref_heldout,counts=reference['search'],reference['heldout'],reference['counts']
 if any(v is None or not math.isfinite(v) or v<=0 for v in [ref_search.get('accuracy'),ref_heldout.get('accuracy')]):raise RuntimeError('Nonfinite/zero exact reference accuracy')
 if any(counts[n]==0 for n in scope.names):raise RuntimeError('An eligible multiplication site was not executed; refusing incomplete layer coverage')
 return model,scope,folder,reference_signature,search_data,heldout_data,ref_search,ref_heldout,counts

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--prepare',action='store_true',help='Build current-RTL LUTs and verify FP32 model ports on CPU; no inference')
 p.add_argument('--force-prepare',action='store_true')
 p.add_argument('--fp32-verify-samples',type=int,default=4096)
 p.add_argument('--designs',nargs='+',choices=list(rtl.DESIGNS),default=list(rtl.DESIGNS))
 p.add_argument('--numeric-modes',nargs='+',choices=list(rtl.FORMATS),default=['uint8','int8','fixed8','fp8','fp32'])
 p.add_argument('--models',nargs='+',choices=['hubert','gpt2','lenet','bert'],default=['hubert','gpt2','lenet','bert'])
 p.add_argument('--device',default='cuda:0')
 p.add_argument('--jobs',type=int,default=18,help='CPU preparation processes; never 18 competing inference processes on one GPU')
 p.add_argument('--compile-threads',type=int,default=18)
 p.add_argument('--data-workers',type=int,default=4)
 p.add_argument('--batch-size',type=int,default=4,help='GPU inference batch; increase if GPU memory permits')
 p.add_argument('--product-chunk',type=int,default=32)
 p.add_argument('--tile-group',type=int,default=8)
 p.add_argument('--row-group',type=int,default=4)
 p.add_argument('--finite-check-interval',type=int,default=64,help='Batches between early nonfinite checks; always checked at evaluation end')
 p.add_argument('--population',type=int,default=12)
 p.add_argument('--generations',type=int,default=12)
 p.add_argument('--patience',type=int,default=3)
 p.add_argument('--max-evals',type=int,default=48)
 p.add_argument('--max-seconds',type=float,default=0)
 p.add_argument('--max-accuracy-drop',type=float,default=.02,help='Preferred maximum relative accuracy loss, inclusive')
 p.add_argument('--worst-case-accuracy-drop',type=float,default=.03,help='Hard relative loss limit; fallback only if no nonzero-layer candidate meets preferred limit')
 p.add_argument('--all-layer-max-drop',type=float,default=.01,help='Skip NSGA-II when all-layer relative search loss is strictly below this threshold; 0 requires no degradation')
 p.add_argument('--max-samples',type=int,help='Debug subset only; labels results as subset')
 p.add_argument('--seed',type=int,default=42)
 p.add_argument('--hide-progress',action='store_true')
 p.add_argument('--no-compile-products',action='store_true',help='Keep products on CUDA but disable TorchInductor fusion')
 p.add_argument('--cache',type=Path,default=rtl.CACHE)
 p.add_argument('--out-dir',type=Path,default=DEFAULT_OUT)
 p.add_argument('--no-resume',action='store_true')
 p.add_argument('--no-preload-data',action='store_true',help='Read/tokenize evaluation examples on demand instead of caching CPU tensors')
 p.add_argument('--fast',action='store_true',help='Development subset: at most 128 samples and 32 search evaluations; not final accuracy evidence')
 args=p.parse_args()
 if min(args.jobs,args.compile_threads,args.batch_size,args.product_chunk,args.tile_group,args.row_group,args.population,args.fp32_verify_samples,args.finite_check_interval)<1 or args.max_evals<2 or min(args.generations,args.patience,args.data_workers,args.max_seconds)<0:p.error('Invalid worker/search/tile count')
 if not 0<=args.all_layer_max_drop<=args.max_accuracy_drop<=args.worst_case_accuracy_drop<1:p.error('Require 0 <= all-layer-max-drop <= max-accuracy-drop <= worst-case-accuracy-drop < 1')
 if args.max_samples is not None and args.max_samples<2:p.error('At least two examples are required')
 if args.fast:
  args.max_samples=args.max_samples or 128
  args.population=min(args.population,8);args.generations=min(args.generations,8);args.max_evals=min(args.max_evals,32);args.patience=min(args.patience,3)
 if args.prepare:
  rtl.prepare(args.cache,args.designs,args.jobs,args.fp32_verify_samples,args.force_prepare);return 0
 if not args.device.startswith('cuda') or not torch.cuda.is_available():p.error('Working CUDA is required for application inference; no CPU fallback. Repair the NVIDIA driver or run on a CUDA host. CPU --prepare remains available.')
 for d in args.designs:
  if not rtl.valid_entry(args.cache,d):p.error(f'Missing/stale backend {d}; run --prepare first')
 os.environ['TORCHINDUCTOR_COMPILE_THREADS']=str(args.compile_threads)
 os.environ.setdefault('TORCHINDUCTOR_CACHE_DIR',str(args.cache/'inductor'))
 os.environ.setdefault('TRITON_CACHE_DIR',str(args.cache/'triton'))
 import torch._inductor.config as ind_config
 ind_config.compile_threads=args.compile_threads
 torch.cuda.set_device(torch.device(args.device).index or 0)
 torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False
 random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
 args.out_dir.mkdir(parents=True,exist_ok=True)
 lock=(args.out_dir/'.run.lock').open('a')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:p.error('Another runner owns this output directory; choose a separate --out-dir')
 from Applications import run_layer_search as app
 # Only reuse model loading, layer/attention interception, FP32 evaluation,
 # and NSGA-II. Never call its obsolete RTL preparation or Genus-energy path.
 configuration={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()}
 configuration.update(scope='multiplier-only replacement; FP32 accumulation and remaining arithmetic',gpu=torch.cuda.get_device_name(),torch=torch.__version__)
 save(args.out_dir/'configuration.json',configuration)
 code_sources=[Path(__file__),Path(rtl.__file__),Path(app.__file__),Path(app.old.__file__),Path(rtl.legacy.__file__)]
 code_identity={str(s.relative_to(ROOT)):rtl.digest(s) for s in code_sources}
 failures=0
 proposed_group=[d for d in args.designs if d in ('proposed','four-regions','four-computation-pipeline')]
 other_group=[d for d in args.designs if d not in ('proposed','four-regions','four-computation-pipeline')]
 design_groups=[g for g in (proposed_group,other_group) if g]
 for design_group in design_groups:
  for name in args.models:
   application_rows=[]
   try:
    model,scope,folder,reference_signature,search_data,heldout_data,ref_search,ref_heldout,counts=load_reference(name,args,app,configuration,code_identity)
   except Exception as error:
    for design in design_group:
     for mode in args.numeric_modes:
      failures+=1
      failed={'job':f'{name}/{design}/{mode}','model':name,'design':design,'numeric_mode':mode,'status':'FAILED_REFERENCE','error':str(error)}
      update_summary(args.out_dir/'comparison.csv',failed);application_rows.append(failed)
    print('FAILED REFERENCE',name,str(error),flush=True)
    print_application_summary(name,application_rows)
    import gc;gc.collect();gpu_batches.cache_clear();app.evaluation_loader.cache_clear();torch.cuda.empty_cache()
    continue
   print_accuracy(f'{name}: reference search',ref_search)
   print_accuracy(f'{name}: reference held-out',ref_heldout)
   for design in design_group:
    for mode in args.numeric_modes:
     job=f'{name}/{design}/{mode}';target=folder/f'{design}_{mode}';target.mkdir(parents=True,exist_ok=True)
     signature=fingerprint({'reference':reference_signature,'rtl':rtl.identity(design),'format':mode,
      'search_settings':{k:configuration[k] for k in ['population','generations','patience','max_evals','max_seconds','max_accuracy_drop','worst_case_accuracy_drop','all_layer_max_drop','product_chunk','tile_group','row_group','no_compile_products']}})
     result_path=target/'result.json'
     if result_path.exists() and not args.no_resume:
      previous=json.loads(result_path.read_text())
      if previous.get('signature')==signature and previous.get('status')=='completed':
       update_summary(args.out_dir/'comparison.csv',previous['summary']);application_rows.append(previous['summary'])
       print(f"RESUME completed {job}: held-out accuracy={percent(previous['summary'].get('heldout_accuracy'))}",flush=True);continue
     base={'job':job,'model':name,'design':design,'numeric_mode':mode,'signature':signature,'status':'running',
      'reference_search_accuracy':ref_search['accuracy'],'reference_heldout_accuracy':ref_heldout['accuracy'],
      'total_layers':len(scope.names),'dataset_scope':'subset' if args.max_samples else 'full available evaluation split',
      'search_samples':len(search_data),'heldout_samples':len(heldout_data),'gpu':torch.cuda.get_device_name(),
      'seed':args.seed,'batch_size':args.batch_size,'max_accuracy_drop':args.max_accuracy_drop,'worst_case_accuracy_drop':args.worst_case_accuracy_drop,'all_layer_max_drop':args.all_layer_max_drop,
      'product_chunk':args.product_chunk,'tile_group':args.tile_group,'row_group':args.row_group}
     update_summary(args.out_dir/'comparison.csv',base)
     backend=None;started=time.monotonic()
     try:
      backend=rtl.ProductBackend(design,mode,args.device,args.cache,args.product_chunk,not args.no_compile_products,args.tile_group,args.row_group)
      def candidate(genes):
       candidate_path=target/('candidate_'+''.join(map(str,genes))+'.json')
       if not args.no_resume and candidate_path.exists():
        cached=json.loads(candidate_path.read_text())
        if cached.get('signature')==signature:
         print_accuracy(f'{job}: {sum(genes)}/{len(genes)} layers (cached search)',cached['evaluation']);return cached['evaluation']
       if not any(genes):row=dict(ref_search)
       else:
        with scope.configure(model,genes,backend):row=evaluate(model,search_data,name,args,f'{job}: {sum(genes)}/{len(genes)} layers')
       save(candidate_path,{'signature':signature,'genes':list(genes),'evaluation':row})
       drop=relative_drop(ref_search['accuracy'],row.get('accuracy'))
       append_candidate(args.out_dir/'candidates.csv',{'job':job,'signature':signature,'genes':''.join(map(str,genes)),
        'approximate_layers':sum(genes),'accuracy':row.get('accuracy'),'relative_drop':drop if math.isfinite(drop) else None,
        'failure':row.get('failure'),'seconds_per_sample':row.get('seconds_per_sample')})
       if all(genes):
        stage=dict(base,status='all_layers_evaluated',all_layers_accuracy=row.get('accuracy'),
         all_layers_relative_drop=drop if math.isfinite(drop) else None,all_layers_no_degradation=drop==0,
         all_layers_early_stop=early_stop(drop,args.all_layer_max_drop))
        update_summary(args.out_dir/'comparison.csv',stage)
        print(f"ALL LAYERS {job}: accuracy={percent(row.get('accuracy'))}, relative drop={percent(drop)}",flush=True)
       return row
      cached_genes=[]
      if not args.no_resume:
       for cp in sorted(target.glob('candidate_*.json'),key=lambda p:p.stat().st_mtime):
        try:
         cdata=json.loads(cp.read_text())
         if cdata.get('signature')==signature and isinstance(cdata.get('genes'),list):
          cached_genes.append(tuple(int(x) for x in cdata['genes']))
        except Exception:pass
      # Same seeds on resumed and uninterrupted jobs; cached evaluations replay
      # decisions without changing the NSGA random sequence.
      random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
      selected,archive,status=search_layers(len(scope.names),ref_search['accuracy'],candidate,args,cached_genes=cached_genes)
      if selected is None:raise RuntimeError('No feasible candidate, including exact fallback')
      if any(selected['genes']):
       with scope.configure(model,selected['genes'],backend):heldout=evaluate(model,heldout_data,name,args,f'{job}: held-out')
      else:heldout=dict(ref_heldout)
      drop=relative_drop(ref_heldout['accuracy'],heldout.get('accuracy'))
      approximate=sum(v for bit,v in zip(selected['genes'],counts.values()) if bit);total=sum(counts.values())
      summary=dict(base,status='completed',all_layers_accuracy=status['all_layers_accuracy'],all_layers_relative_drop=status['all_layers_relative_drop'],
       all_layers_no_degradation=relative_drop(ref_search['accuracy'],status['all_layers_accuracy'])==0,
       all_layers_early_stop=status['all_layers_early_stop'],selected_layers=selected['approximate_layers'],
       selected_accuracy_tier=status['selected_accuracy_tier'],
       selected_search_accuracy=selected['accuracy'],heldout_accuracy=heldout.get('accuracy'),heldout_relative_drop=drop if math.isfinite(drop) else None,
       heldout_feasible=drop<=args.worst_case_accuracy_drop,heldout_preferred=drop<=args.max_accuracy_drop,
       heldout_accuracy_tier=accuracy_tier(drop,args.max_accuracy_drop,args.worst_case_accuracy_drop),heldout_no_degradation=drop==0,
       numerical_status=heldout.get('failure','finite_outputs'),
       approximate_multiplications_per_sample=approximate,total_multiplications_per_sample=total,
       multiplication_coverage=approximate/total if total else 0,stop_reason=status['stop_reason'],evaluations=status['evaluations'],
       gpu_seconds_per_sample=heldout.get('seconds_per_sample'),wall_seconds=time.monotonic()-started,
       latency_scope='CUDA numerical emulation including first-use compilation where applicable; not FPGA/ASIC latency',hardware_energy_pj=None,
       product_backend='cuda_eager' if args.no_compile_products or backend.compile_fallback_reason else 'torch_compile_cuda',compile_fallback=backend.compile_fallback_reason)
      result={'signature':signature,'status':'completed','summary':summary,'search_status':status,'selected':selected,'archive':archive,
       'heldout':heldout,'selected_layer_names':[n for n,g in zip(scope.names,selected['genes']) if g],
       'rtl_identity':rtl.identity(design),'scope':'multiplier products only; attention QK/AV and Linear/Conv; FP32 accumulation/adapters'}
      save(result_path,result);update_summary(args.out_dir/'comparison.csv',summary)
      application_rows.append(summary)
      print(f"COMPLETED {job}: held-out accuracy={percent(summary['heldout_accuracy'])}, relative drop={percent(summary['heldout_relative_drop'])}, held-out feasible={summary['heldout_feasible']}; {status['stop_reason']}",flush=True)
     except (torch.cuda.OutOfMemoryError,RuntimeError,ValueError) as e:
      failures+=1;failed=dict(base,status='FAILED',error=str(e),wall_seconds=time.monotonic()-started)
      save(result_path,{'signature':signature,'status':'FAILED','summary':failed});update_summary(args.out_dir/'comparison.csv',failed)
      application_rows.append(failed)
      print('FAILED',job,str(e),flush=True)
     finally:
      del backend
      # Keep free allocator blocks for the next candidate/design instead of
      # forcing repeated CUDA allocations. Release at application boundaries.
      import gc;gc.collect()
   print_application_summary(name,application_rows)
   del model
   gpu_batches.cache_clear();app.evaluation_loader.cache_clear();torch.cuda.empty_cache()
 print('Consolidated results:',args.out_dir/'comparison.csv',flush=True)
 return int(failures>0)

if __name__=='__main__':raise SystemExit(main())
