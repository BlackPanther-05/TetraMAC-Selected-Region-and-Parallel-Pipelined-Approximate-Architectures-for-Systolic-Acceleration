"""Current multiplier RTL -> exhaustive 8-bit LUTs and checked FP32 CUDA models.
Only multiplication is replaced; layer accumulation/adapters remain FP32.
"""
import concurrent.futures
import hashlib
import json
import math
from pathlib import Path
import subprocess
import warnings
from functools import lru_cache
import numpy as np
import torch
from torch.nn import functional as F
import torch._dynamo.config as _dyn_config
_dyn_config.recompile_limit=max(getattr(_dyn_config,'recompile_limit',8),256)
if hasattr(_dyn_config,'accumulated_recompile_limit'):
 _dyn_config.accumulated_recompile_limit=max(_dyn_config.accumulated_recompile_limit,1024)
if hasattr(_dyn_config,'cache_size_limit'):
 _dyn_config.cache_size_limit=max(_dyn_config.cache_size_limit,256)
from Applications import rtl_layer_backend as legacy

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'Applications/multiplier_application_cache'
DESIGNS={
 'proposed':'RTL_proposed_Approx_t',
 'four-regions':'RTL_proposed_Approx_t_Parallel_four_regions',
 'four-computation-pipeline':'RTL_proposed_Approx_t_prallel_four_computation_pipeline',
 'base':'RTL_base', 'ampps':'RTL_SOTA/AMPPS', 'pctm':'RTL_SOTA/PCTM',
 'opact':'RTL_SOTA/OPACT', 'scaletrim':'RTL_SOTA/scaleTRIM'}
FORMATS=legacy.FORMATS
MODES=('uint8','int8','fixed8','fp8','fp32')
MODULES=('unsigned_int_mul','signed_int_mul','fixed_point_mul','fp8_e4m3_mul','floating_point_mul')
SOTA={'ampps','pctm','opact','scaletrim'}

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def sources(design):
 paths=sorted((ROOT/'Multiplier'/DESIGNS[design]).glob('*.v'))
 if design in SOTA:paths.append(ROOT/'Multiplier/Test_Bench/SOTA/common/sota_fp8_e4m3_wrappers.v')
 return paths

def identity(design):
 return {'rtl':{str(p.relative_to(ROOT)):digest(p) for p in sources(design)},
         'model_sha256':digest(__file__),'legacy_model_sha256':digest(legacy.__file__),
         'mask':63 if design in SOTA or design=='base' else None,
         'lane_policy':'spatial 2x2: region=2*(output_row%2)+(output_column%2)' if design=='four-computation-pipeline' else 'scalar'}

def modern_fp32_bits(a,b,region=None):
 """Tensor translation of guarded four-region RTL and FP32 packaging."""
 a,b=a.to(torch.int64),b.to(torch.int64)
 ea,eb=(a>>23)&255,(b>>23)&255
 fa,fb=a&0x7fffff,b&0x7fffff
 def normalize(e,f):
  m=f|((e!=0).to(torch.int64)<<23);z=torch.zeros_like(m)
  for step in (16,8,4,2,1):
   empty=(m>>(24-step))==0
   m=torch.where(empty,m<<step,m);z=z+empty.to(torch.int64)*step
  return m&0x7fffff,z
 x,za=normalize(ea,fa);y,zb=normalize(eb,fb)
 rx,ry=(x>>22,y>>22) if region is None else (region//2,region%2)
 cx,cy=(1+2*rx)*(1<<21),(1+2*ry)*(1<<21)
 dx,dy=x-cx,y-cy;sx,sy=15+rx,15+ry
 qx=(dx.abs()+(1<<(sx-1)))>>sx
 qy=(dy.abs()+(1<<(sy-1)))>>sy
 scale=1<<23
 base=(scale+cy)*(scale+x)+(scale+cx)*(scale+y)-(scale+cx)*(scale+cy)
 correction=(qx*qy)<<(sx+sy)
 numerator=base+torch.where((dx<0)^(dy<0),-correction,correction)
 product=(numerator>>21)&((1<<27)-1)
 biased=torch.where(ea!=0,ea,1)+torch.where(eb!=0,eb,1)-127-za-zb
 high=(product>>26)&1
 amount=torch.maximum(high,1-biased).clamp(0,27)
 p=(product>>amount)|((product&((1<<amount)-1))!=0).to(torch.int64)
 rounded=(p>>2)+(((p&2)!=0)&(((p&1)!=0)|((p&4)!=0))).to(torch.int64)
 carry=rounded>=(1<<24)
 rounded=torch.where(carry,rounded>>1,rounded)
 exponent=torch.where(biased<1,torch.ones_like(biased),biased+high)+carry.to(torch.int64)
 encoded=torch.where(rounded>=(1<<23),exponent,0)
 sign=(a^b)&0x80000000
 out=sign|((encoded&255)<<23)|(rounded&0x7fffff)
 out=torch.where((rounded>=(1<<23))&(exponent>254),sign|0x7f800000,out)
 zero_a=(ea==0)&(fa==0);zero_b=(eb==0)&(fb==0)
 inf_a=(ea==255)&(fa==0);inf_b=(eb==255)&(fb==0)
 nan=((ea==255)&(fa!=0))|((eb==255)&(fb!=0))|(inf_a&zero_b)|(inf_b&zero_a)
 out=torch.where(zero_a|zero_b,sign,out)
 out=torch.where(inf_a|inf_b,sign|0x7f800000,out)
 return torch.where(nan,torch.full_like(out,0x7fc00000),out)

def fp32_bits(a,b,design,region=None):
 if design=='four-regions':return modern_fp32_bits(a,b)
 if design=='four-computation-pipeline':return modern_fp32_bits(a,b,region)
 return legacy.fp32_bits(a,b,'proposed_2' if design=='proposed' else design)

def bench(design,mode):
 w=32 if mode=='fp32' else 8;pw=w if mode in ('fp32','fp8') else 16
 module=MODULES[MODES.index(mode)]
 if design in SOTA:module=design+'_'+module
 params=' #(.WIDTH(W))' if mode not in ('fp32','fp8') else ''
 piped=design=='four-computation-pipeline'
 if piped:
  ports=['.clk(clk)','.rst(rst)']
  for i in range(4):ports +=[f'.A{i}(a)',f'.B{i}(b)',f'.R{i}(p[{i}])',f'.in_valid{i}(iv)',f'.out_valid{i}(pv[{i}])']
 else:
  ports=['.A(a)','.B(b)','.R(p[0])']
  if design=='base' or design in SOTA:ports+= [f'.Conf_Bit_Mask({22 if mode=="fp32" else 6}\'d63)']
 inst=module+params+' dut('+','.join(ports)+');'
 if not piped:inst+='\nassign p[1]=p[0];assign p[2]=p[0];assign p[3]=p[0];assign pv={4{iv}};'
 return '''`timescale 1ns/1ps
module product_tb;
 localparam W=%d,PW=%d,LAT=%d;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,iv=0;reg [W-1:0] a=0,b=0;
 wire [PW-1:0] p[0:3];wire [3:0] pv;
 %s
 integer fi,fo,got,sent=0,received=0,drain=0,j;integer ids[0:3];
 reg [4095:0] ip,op;
 initial begin
  if(!$value$plusargs("INPUT=%%s",ip)||!$value$plusargs("OUTPUT=%%s",op))$fatal(1,"Paths required");
  fi=$fopen(ip,"r");fo=$fopen(op,"w");if(!fi||!fo)$fatal(1,"File open");
  for(j=0;j<4;j=j+1)ids[j]=-1;
  repeat(2)@(posedge clk);@(negedge clk);rst=0;
  while(drain<4)begin
   got=$fscanf(fi,"%%h %%h\\n",a,b);iv=(got==2);
   if(!iv)begin a=0;b=0;drain=drain+1;end
   for(j=3;j>0;j=j-1)ids[j]=ids[j-1];ids[0]=iv?sent:-1;
   if(iv)sent=sent+1;
   @(posedge clk);#0.1;
   if(ids[LAT]>=0)begin
    if(pv!==4'b1111)$fatal(1,"Valid alignment");
    $fwrite(fo,"%%h %%h %%h %%h\\n",p[0],p[1],p[2],p[3]);received=received+1;
   end
   @(negedge clk);
  end
  if(received!=sent)$fatal(1,"Missing products");
  $fclose(fi);$fclose(fo);$finish;
 end
endmodule
'''%(w,pw,3 if piped else 0,inst)

def run(cmd,log):
 with log.open('a') as f:p=subprocess.run(list(map(str,cmd)),stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError(f'RTL preparation failed; see {log}')

def decode(bits,mode):
 if mode=='fp8':
  sign=1-2*((bits>>7)&1).astype(np.int32);e=(bits>>3)&15;f=bits&7
  result=sign*np.where(e==0,f/8.,1+f/8.)*np.exp2(np.where(e==0,1,e.astype(np.int32))-7)
  return np.where((e==15)&(f==7),np.nan,result).astype(np.float32)
 if mode=='uint8':return bits.astype(np.float32)
 signed=bits.astype(np.int64);signed=np.where(signed&32768,signed-65536,signed)
 return (signed/(16 if mode=='fixed8' else 1)).astype(np.float32)

def valid_entry(cache,design):
 path=Path(cache)/design/'manifest.json'
 if not path.exists():return False
 try:
  m=json.loads(path.read_text())
  required={'pairs32.npy','fp32_bits.npy'}|{f'{mode}{suffix}.npy' for mode in MODES if mode!='fp32' for suffix in ('','_bits')}
  return (m['cpu_rtl_model_check']=='passed' and m['identity']==identity(design)
   and required<=set(m['artifacts'])
   and all((path.parent/n).exists() and digest(path.parent/n)==h for n,h in m['artifacts'].items()))
 except (KeyError,TypeError,json.JSONDecodeError):return False

def prepare_one(design,cache,fp32_samples=4096,force=False):
 cache=Path(cache);out=cache/design;out.mkdir(parents=True,exist_ok=True)
 if not force and valid_entry(cache,design):
  m=json.loads((out/'manifest.json').read_text())
  if m['fp32_random_samples']>=fp32_samples:return {'design':design,'status':'cached'}
 initial_identity=identity(design)
 rng=np.random.default_rng(731)
 special=np.array([0,0x80000000,1,0x80000001,0x007fffff,0x00800000,0x00800001,
  0x3f800000,0xbf800000,0x3f000000,0x3f800001,0x7f7fffff,0xff7fffff,0x7f800000,0xff800000,0x7fc00000,0x7f800001,0x33800000,0x34000000],dtype=np.uint32)
 pairs=np.concatenate([rng.integers(0,2**32,(fp32_samples,2),dtype=np.uint32),np.array(np.meshgrid(special,special)).reshape(2,-1).T])
 # Include normal, balanced-exponent pairs rather than mostly overflow/underflow.
 balanced=rng.integers(0,1<<23,(1024,2),dtype=np.uint32)|np.uint32(127<<23)
 pairs=np.concatenate([pairs,balanced]);np.save(out/'pairs32.npy',pairs)
 codes=np.arange(256,dtype=np.uint32);pairs8=np.column_stack([np.repeat(codes,256),np.tile(codes,256)])
 log=out/'prepare.log';log.write_text('')
 old_threads=torch.get_num_threads();torch.set_num_threads(1)
 # Thread count is process-global; preparation orchestrates separate processes.
 try:
  for mode in MODES:
   vectors=pairs if mode=='fp32' else pairs8
   ip=out/'inputs.txt';ip.write_text(''.join(f'{int(a):x} {int(b):x}\n' for a,b in vectors))
   tb=out/'product_tb.sv';tb.write_text(bench(design,mode));op=out/f'{mode}.txt'
   run(['iverilog','-g2012','-s','product_tb','-o',out/'product.vvp',*sources(design),tb],log)
   run(['vvp',out/'product.vvp',f'+INPUT={ip}',f'+OUTPUT={op}'],log)
   lines=op.read_text().splitlines()
   if len(lines)!=len(vectors):raise RuntimeError(f'Incomplete {design}/{mode}: {len(lines)}')
   try:bits=np.array([[int(x,16) for x in line.split()] for line in lines],dtype=np.uint32)
   except ValueError as e:raise RuntimeError(f'Unknown RTL product in {design}/{mode}') from e
   if bits.shape!=(len(vectors),4):raise RuntimeError('Missing lane outputs')
   np.save(out/f'{mode}_bits.npy',bits)
   if mode=='fp32':
    a,b=[torch.from_numpy(vectors[:,i].astype(np.int64)) for i in (0,1)]
    for lane in range(4 if design=='four-computation-pipeline' else 1):
     actual=fp32_bits(a,b,design,torch.tensor(lane)).numpy()
     bad=np.flatnonzero(actual!=bits[:,lane])
     if len(bad):raise AssertionError(f'{design} lane {lane}: {len(bad)} FP32 mismatches; first {vectors[bad[0]]}, RTL={bits[bad[0],lane]:x}, model={actual[bad[0]]:x}')
   else:
    decoded=decode(bits,mode).T.copy()
    np.save(out/f'{mode}.npy',decoded)
   op.unlink()
 finally:torch.set_num_threads(old_threads)
 if initial_identity!=identity(design):raise RuntimeError('Source changed during preparation; rerun')
 artifacts={p.name:digest(p) for p in out.glob('*.npy')}
 manifest={'identity':initial_identity,'artifacts':artifacts,'fp32_random_samples':fp32_samples,
 'fp32_vectors':len(pairs),'eight_bit_pairs_per_lane':65536,'cpu_rtl_model_check':'passed',
 'gpu_check':'required at inference startup; not implied by CPU preparation'}
 temp=out/'manifest.tmp';temp.write_text(json.dumps(manifest,indent=2)+'\n');temp.replace(out/'manifest.json')
 for name in ['inputs.txt','product.vvp']: (out/name).unlink(missing_ok=True)
 return {'design':design,'status':'prepared','fp32_vectors':len(pairs)}

def _prepare_job(args):return prepare_one(*args)
def prepare(cache=CACHE,designs=None,jobs=18,fp32_samples=4096,force=False):
 designs=list(designs or DESIGNS)
 # Separate processes avoid races in PyTorch's global CPU thread pool.
 with concurrent.futures.ProcessPoolExecutor(max_workers=min(jobs,len(designs))) as pool:
  for result in pool.map(_prepare_job,[(d,str(cache),fp32_samples,force) for d in designs]):print(result,flush=True)

def _reduce_selected(a,b,region):
 return modern_fp32_bits(a,b).to(torch.int32).contiguous().view(torch.float32).sum(-2)
def _reduce_pipeline(a,b,region):
 return modern_fp32_bits(a,b,region).to(torch.int32).contiguous().view(torch.float32).sum(-2)
def _reduce_table(a,b,region,table):
 return table.reshape(-1)[region*65536+a*256+b].sum(-2)
def _reduce_table_k(a,b,region,table):
 return table.reshape(-1)[region*65536+a*256+b].sum(-2).sum(-2)

@lru_cache(maxsize=4)
def compiled_modern(kind):
 return torch.compile({'four-regions':_reduce_selected,'four-computation-pipeline':_reduce_pipeline,'lut':_reduce_table,'lut_k':_reduce_table_k}[kind],fullgraph=True,dynamic=True)

class ProductBackend(legacy.ProductBackend):
 def __init__(self,design,mode,device='cuda',cache=CACHE,chunk=32,compile_products=True,
              tile_group=4,row_group=4,product_backend=None,verify_backend=True):
  if not valid_entry(cache,design):raise RuntimeError(f'Missing/stale RTL cache for {design}; run --prepare')
  self.design,self.mode,self.device,self.chunk=design,mode,device,chunk
  self.tile_group,self.row_group=tile_group,row_group
  out=Path(cache)/design
  self.table=None if mode=='fp32' else torch.from_numpy(np.load(out/f'{mode}.npy')).to(device)
  self._compiled=None;self._compiled_k=None;self._regions={};self._zero_region=None;self.compile_fallback_reason=None;self._legacy_compiled=False
  def reduce_fp(av,bv,region):return fp32_bits(av,bv,design,region).to(torch.int32).contiguous().view(torch.float32).sum(-2)
  def reduce_lut(av,bv,region,table):return table.reshape(-1)[region*65536+av*256+bv].sum(-2)
  self._reduce=reduce_fp if mode=='fp32' else lambda a,b,r:reduce_lut(a,b,r,self.table)
  if compile_products:
   # One entry graph per backend; native TorchInductor fuses product and reduction.
   if mode=='fp32' and design not in ('four-regions','four-computation-pipeline'):
    self._compiled=legacy._compiled_kernel('proposed_2' if design=='proposed' else design);self._legacy_compiled=True
   else:
    self._compiled=compiled_modern(design if mode=='fp32' else 'lut')
    if mode!='fp32':self._compiled_k=compiled_modern('lut_k')
  if verify_backend and str(device).startswith('cuda') and mode=='fp32':
   pairs=np.load(out/'pairs32.npy');expected=np.load(out/'fp32_bits.npy')
   a,b=[torch.tensor(pairs[:,i].astype(np.int64),device=device) for i in (0,1)]
   for lane in range(4 if design=='four-computation-pipeline' else 1):
    actual=fp32_bits(a,b,design,torch.tensor(lane,device=device))
    if not torch.equal(actual,torch.tensor(expected[:,lane].astype(np.int64),device=device)):
     raise RuntimeError(f'CUDA/RTL mismatch {design}/lane{lane}')

  if verify_backend and str(device).startswith('cuda') and self._compiled is not None:
   sample_a=torch.tensor([[.25,-.75,1.5],[1.,0.,-.125]],device=device)
   sample_b=torch.tensor([[1.,-.5,.25],[.5,.75,-.25],[-1.,.125,1.]],device=device)
   actual=self.matmul(sample_a,sample_b)
   saved,saved_k=self._compiled,self._compiled_k;self._compiled=None;self._compiled_k=None
   expected=self.matmul(sample_a,sample_b);self._compiled,self._compiled_k=saved,saved_k
   torch.testing.assert_close(actual,expected,equal_nan=True,rtol=1e-5,atol=1e-6)

 def matmul(self,a,b):
  # Disable active TorchFunctionMode (e.g. AttentionProducts) inside backend matmul
  # so internal tensor ops do not incur Python dispatch overhead or cause Dynamo
  # to guard/recompile on transient attention hook state.
  with torch._C.DisableTorchFunction():
   a,b=a.float(),b.float();aq,sa,oa=self.encode(a);bq,sb,ob=self.encode(b)
   batch=torch.broadcast_shapes(a.shape[:-2],b.shape[:-2]);m,k,n=a.shape[-2],a.shape[-1],b.shape[-1]
   aq=aq.expand(*batch,*a.shape[-2:]);bq=bq.expand(*batch,*b.shape[-2:])
   total_groups=(n+self.chunk-1)//self.chunk
   pad_n=total_groups*self.chunk-n
   bq_pad=F.pad(bq,(0,pad_n)) if pad_n else bq
   out=torch.zeros((*batch,m,n),device=a.device,dtype=torch.float32)
   scale=sa*sb
   if self._zero_region is None or self._zero_region.device!=a.device:
    self._zero_region=torch.zeros((),device=a.device,dtype=torch.int64)
   zero_region=self._zero_region
   if a.is_cuda and self._compiled is not None:
    if self.mode!='fp32':
     eff_rg,eff_tg=max(self.row_group,32),max(self.tile_group,32)
    elif self.design in ('proposed','four-regions','four-computation-pipeline','base','scaletrim'):
     eff_rg,eff_tg=max(self.row_group,8),max(self.tile_group,16)
    else:
     eff_rg,eff_tg=self.row_group,self.tile_group
   else:
    eff_rg,eff_tg=self.row_group,self.tile_group
   from torch._dynamo.exc import FailOnRecompileLimitHit
   if self.mode!='fp32' and self._compiled_k is not None and a.is_cuda:
    k_full=(k//self.chunk)*self.chunk
    kc_total=k_full//self.chunk
    if kc_total>0:
     aq_full=aq[...,:k_full].reshape(*batch,m,kc_total,self.chunk).unsqueeze(-4).unsqueeze(-1)
     bq_full=bq_pad[...,:k_full,:].reshape(*batch,kc_total,self.chunk,total_groups,self.chunk).movedim(-2,-4).unsqueeze(-4)
    B=math.prod(batch) if batch else 1
    for i in range(0,m,self.chunk*eff_rg):
     rows=min(self.chunk*eff_rg,m-i)
     for j in range(0,n,self.chunk*eff_tg):
      columns=min(self.chunk*eff_tg,n-j);groups=(columns+self.chunk-1)//self.chunk
      g0=j//self.chunk
      if self.design=='four-computation-pipeline':
       key=('k',i%2,j%2,rows,groups,self.chunk,str(a.device))
       if key not in self._regions:
        r=((torch.arange(rows,device=a.device)+i)%2*2).view(1,rows,1,1,1)
        c=((torch.arange(groups*self.chunk,device=a.device)+j)%2).view(groups,1,1,1,self.chunk)
        self._regions[key]=r+c
       region_k=self._regions[key]
      else:region_k=zero_region
      acc=torch.zeros((*batch,groups,rows,self.chunk),device=a.device,dtype=torch.float32)
      try:
       if kc_total>0:
        kc_step=max(1,min(kc_total,(128*1024*1024)//max(1,B*rows*groups*self.chunk*self.chunk)))
        for tc in range(0,kc_total,kc_step):
         av=aq_full[...,i:i+rows,tc:tc+kc_step,:,:].contiguous()
         bv=bq_full[...,g0:g0+groups,:,tc:tc+kc_step,:,:].contiguous()
         acc+=self._compiled_k(av,bv,region_k,self.table)
       if k_full<k:
        av=aq[...,i:i+rows,k_full:k].reshape(*batch,rows,1,k-k_full).unsqueeze(-4).unsqueeze(-1).contiguous()
        bv=bq_pad[...,k_full:k,j:j+groups*self.chunk].reshape(*batch,1,k-k_full,groups,self.chunk).movedim(-2,-4).unsqueeze(-4).contiguous()
        acc+=self._compiled_k(av,bv,region_k,self.table)
      except FailOnRecompileLimitHit:
       self._compiled=None;self._compiled_k=None;self.compile_fallback_reason='Dynamo recompilation limit; same-device eager CUDA products'
       warnings.warn(self.compile_fallback_reason,RuntimeWarning)
       return self.matmul(a,b)
      out[...,i:i+rows,j:j+columns]=acc.movedim(-3,-2).flatten(-2)[...,:columns]*scale
    if self.mode=='uint8':
     out+=sa*ob*aq.float().sum(-1,keepdim=True)
     out+=sb*oa*bq.float().sum(-2,keepdim=True)
     out+=k*oa*ob
    return out
   aq_tiled=aq.unsqueeze(-3).unsqueeze(-1)
   bq_tiled=bq_pad.reshape(*batch,k,total_groups,self.chunk).movedim(-2,-3).unsqueeze(-3)
   for i in range(0,m,self.chunk*eff_rg):
    rows=min(self.chunk*eff_rg,m-i)
    for j in range(0,n,self.chunk*eff_tg):
     columns=min(self.chunk*eff_tg,n-j);groups=(columns+self.chunk-1)//self.chunk
     g0=j//self.chunk
     if self.design=='four-computation-pipeline':
      key=(i%2,j%2,rows,groups,self.chunk,str(a.device))
      if key not in self._regions:
       r=((torch.arange(rows,device=a.device)+i)%2*2).view(1,rows,1,1)
       c=((torch.arange(groups*self.chunk,device=a.device)+j)%2).view(groups,1,1,self.chunk)
       self._regions[key]=r+c
      region=self._regions[key]
     else:region=zero_region
     acc=torch.zeros((*batch,groups,rows,self.chunk),device=a.device,dtype=torch.float32)
     for t in range(0,k,self.chunk):
      av=aq_tiled[...,i:i+rows,t:t+self.chunk,:]
      bv=bq_tiled[...,g0:g0+groups,:,t:t+self.chunk,:]
      try:
       if self._compiled is None:reduced=self._reduce(av,bv,region)
       elif self._legacy_compiled:reduced=self._compiled(av.contiguous(),bv.contiguous())
       elif self.mode=='fp32':reduced=self._compiled(av.contiguous(),bv.contiguous(),region)
       else:reduced=self._compiled(av.contiguous(),bv.contiguous(),region,self.table)
      except FailOnRecompileLimitHit:
       self._compiled=None;self._compiled_k=None;self.compile_fallback_reason='Dynamo recompilation limit; same-device eager CUDA products'
       warnings.warn(self.compile_fallback_reason,RuntimeWarning)
       reduced=self._reduce(av,bv,region)
      acc+=reduced
     out[...,i:i+rows,j:j+columns]=acc.movedim(-3,-2).flatten(-2)[...,:columns]*scale
   if self.mode=='uint8':
    out+=sa*ob*aq.float().sum(-1,keepdim=True)
    out+=sb*oa*bq.float().sum(-2,keepdim=True)
    out+=k*oa*ob
   return out
