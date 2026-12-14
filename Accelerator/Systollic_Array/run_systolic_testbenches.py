#!/usr/bin/env python3
"""End-to-end square systolic matmul regression; five formats, nine arrays.
8-bit operand coverage is exhaustive across PEs, not all possible matrices.
FP32 uses corners and deterministic sampled full matrices.
"""
import argparse, concurrent.futures, csv, hashlib, json, math, os, random, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ACC=ROOT.parent
sys.path.insert(0,str(ACC/'MAC'))
import run_mac_testbenches as model
from comparison_store import update_comparison
DESIGNS={'proposed':('RTL_proposed_Approx_t',1,False,[2,4,8]),
 'four-regions':('RTL_proposed_Approx_t_Parallel_four_regions',1,False,[2,4,8]),
 'four-computation-pipeline':('RTL_proposed_Approx_t_prallel_four_computation_pipeline',2,True,[1,2,4])}
FORMATS=model.FORMATS

def run_cmd(cmd,log,mode='a'):
 with log.open(mode) as f:
  p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError(f'command failed ({p.returncode}); see {log}')

def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()

def dataset(fmt,n,tile,args):
 rng=random.Random(args.seed+n*31+fmt)
 w=32 if fmt==4 else 8
 one=[1,1,16,0x38,0x3f800000][fmt]
 vals=([0,1,2,127,128,255,0x55,0xaa] if fmt<3 else
       [0,0x80,1,7,8,0x38,0xb8,0x7e,0xfe,0x7f,0xff] if fmt==3 else model.CORNERS)
 matrices=[]
 def put(a,b,kind):matrices.append((a,b,kind))
 # Begin with active data so the bounded VCD window contains real switching.
 for _ in range(2):put([rng.getrandbits(w) for _ in range(n*n)],[rng.getrandbits(w) for _ in range(n*n)],'random')
 put([0]*(n*n),[one]*(n*n),'zero')
 identity=[one if r==c else 0 for r in range(n) for c in range(n)]
 put(identity,[vals[(i+3)%len(vals)] for i in range(n*n)],'identity_left')
 put([vals[i%len(vals)] for i in range(n*n)],identity,'identity_right')
 put([vals[(i*3)%len(vals)] for i in range(n*n)], [vals[(i*7+1)%len(vals)] for i in range(n*n)],'mixed')
 if fmt in [1,2,3,4]:
  neg=[0,255,240,0xb8,0xbf800000][fmt]
  put([one]*(n*n),[one if r%2==0 else neg for r in range(n) for c in range(n)],'cancellation')
 for a in vals:
  for b in vals:put([a]*(n*n),[b]*(n*n),'corner')
 if fmt<4:
  if args.smoke:
   count=args.random_matrices
   for _ in range(count):put([rng.randrange(256) for _ in range(n*n)],[rng.randrange(256) for _ in range(n*n)],'random')
  else:
   # Each N x N output grid covers N^2 distinct (a,b) pairs. Four
   # phase offsets give every fixed-region lane parity all 65,536 pairs.
   for px in range(tile):
    for py in range(tile):
     for aa in range(0,256,n):
      for bb in range(0,256,n):
       a=[(aa+r+px)&255 for r in range(n) for _ in range(n)]
       b=[(bb+c+py)&255 for _ in range(n) for c in range(n)]
       put(a,b,'exhaustive')
 else:
  count=max(args.random_matrices,math.ceil(args.fp32_pairs/(n*n*n)))
  for _ in range(count):put([rng.getrandbits(32) for _ in range(n*n)],[rng.getrandbits(32) for _ in range(n*n)],'random')
 return matrices

def reference_bench(design,fmt):
 _,tile,piped,_=DESIGNS[design]
 width=32 if fmt==4 else 8;pw=width if fmt>=3 else 16
 name=['unsigned_int_mul','signed_int_mul','fixed_point_mul','fp8_e4m3_mul','floating_point_mul'][fmt]
 params=' #(.WIDTH(WIDTH)'+(', .DEC_POINT_POS(4)' if fmt==2 else '')+')' if fmt<3 else (' #(.LOCAL_TEP(1))' if piped and fmt==4 else '')
 if tile==1:
  inst=f'{name}{params} oracle(.A(a),.B(b),.R(p[0]));\n'
  inst+='assign p[1]=p[0];assign p[2]=p[0];assign p[3]=p[0];assign pv={4{iv}};'
 else:
  ports=['.clk(clk)','.rst(rst)'] if piped else []
  for l in range(4):
   ports += [f'.A{l}(a)',f'.B{l}(b)',f'.R{l}(p[{l}])']
   if piped:ports +=[f'.in_valid{l}(iv)',f'.out_valid{l}(pv[{l}])']
  inst=f'{name}{params} oracle('+','.join(ports)+');'
 return '''`timescale 1ns/1ps
module reference_tb;
 localparam WIDTH=%d,PW=%d,LAT=%d;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,iv=0;reg [WIDTH-1:0] a=0,b=0;
 wire [PW-1:0] p[0:3];wire [3:0] pv;
 %s
 integer fi,fo,got,sent=0,drain=0,j;integer ids[0:3];
 reg [4095:0] ip,op;
 initial begin
  if(!$value$plusargs("INPUT=%%s",ip)||!$value$plusargs("OUTPUT=%%s",op)) $fatal(1,"Missing paths");
  fi=$fopen(ip,"r");fo=$fopen(op,"w");if(!fi||!fo) $fatal(1,"Paths");
  for(j=0;j<4;j=j+1) ids[j]=-1;
  repeat(2) @(posedge clk);@(negedge clk);rst=0;
  while(drain<4) begin
   got=$fscanf(fi,"%%h %%h\\n",a,b);
   iv=(got==2);if(!iv) begin a=0;b=0;drain=drain+1;end
   for(j=3;j>0;j=j-1) ids[j]=ids[j-1];ids[0]=iv?sent:-1;
   if(iv) sent=sent+1;
   @(posedge clk);#0.1;
   if(ids[LAT]>=0) begin
    if(pv!==4'b1111) $fatal(1,"Reference valid latency");
    $fwrite(fo,"%%h %%h %%h %%h\\n",p[0],p[1],p[2],p[3]);
   end
   @(negedge clk);
  end
  $fclose(fi);$fclose(fo);$finish;
 end
endmodule
'''%(width,pw,3 if piped else 0,inst)

def pack(values,width):return sum(v<<(i*width) for i,v in enumerate(values))

def test(job,args):
 design,size,fmt=job;folder,tile,piped,_=DESIGNS[design];n=size*tile
 name=f'{design}_{size}x{size}_{FORMATS[fmt]}'
 out=ROOT/('build_retimed' if args.netlist else 'build_smoke' if args.smoke else 'build')/(name+'_'+args.netlist_top if args.netlist else name);out.mkdir(parents=True,exist_ok=True);log=out/'run.log'
 started=time.monotonic();matrices=dataset(fmt,n,tile,args);w=32 if fmt==4 else 8;pw=w if fmt>=3 else 16;aw=32 if fmt>=3 else 24
 sources=sorted((ACC/folder).glob('*.v'))+sorted((ACC/'MAC/RTL').glob('*.v'))
 tested_sources=sources+[ROOT/'RTL/systolic_matmul.v',ROOT/'Test_Bench/matrix_tb.sv',ROOT/'Test_Bench/stream_tb.sv',Path(__file__)]
 if args.netlist:tested_sources.append(args.netlist)
 source_hashes={str(p):digest(p) for p in tested_sources}
 flags=(['-DMAC_QUAD','-DMAC_PIPE'] if tile==2 else [])
 pairs=set()
 for a,b,_ in matrices:
  for r in range(n):
   for c in range(n):
    for k in range(n):pairs.add((a[r*n+k],b[k*n+c]))
 pairs=sorted(pairs)
 ref_input=out/'reference_inputs.txt';ref_output=out/'reference_outputs.txt'
 with ref_input.open('w') as f:
  for a,b in pairs:f.write(f'{a:x} {b:x}\n')
 bench=out/'reference_tb.sv';bench.write_text(reference_bench(design,fmt))
 run_cmd(['iverilog','-g2012','-s','reference_tb',*flags,'-o',str(out/'reference.vvp'),*[str(p) for p in sources],str(bench)],log,'w')
 run_cmd(['vvp',str(out/'reference.vvp'),f'+INPUT={ref_input}',f'+OUTPUT={ref_output}'],log)
 ref={};lines=ref_output.read_text().splitlines();assert len(lines)==len(pairs),'Reference length'
 for pair,line in zip(pairs,lines):
  products=tuple(int(x,16) for x in line.split());assert len(products)==4
  # Independent arithmetic check for the newer exact small-format products.
  if design!='proposed' and fmt<4:
   exact=model.exact_product(fmt,*pair)
   for v in products:
    assert v==exact or (fmt==3 and v&127==exact&127==127),(name,pair,products,exact)
  ref[pair]=products
 vectors=out/'matrices.txt';coverage=[set() for _ in range(tile*tile)];operations=0
 with vectors.open('w') as f:
  for ident,(a,b,kind) in enumerate(matrices):
   result=[];ovbits=0
   for r in range(n):
    for c in range(n):
     region=(r%tile)*tile+c%tile;acc=0;sticky=0
     for k in range(n):
      aa,bb=a[r*n+k],b[k*n+c];v=ref[(aa,bb)][region];operations+=1
      if kind=='exhaustive':coverage[region].add((aa<<8)|bb)
      if fmt>=3:
       prod=model.fp8(v) if fmt==3 else v
       nxt=model.add(acc,prod)
       err=int(nxt&0x7fffffff==0x7f800000 and (acc>>23)&255!=255 and (prod>>23)&255!=255)
      else:
       prod=v if fmt==0 else model.signed(v,pw)
       raw=(acc if fmt==0 else model.signed(acc,aw))+prod
       err=int(raw>=(1<<aw) if fmt==0 else not (-(1<<(aw-1))<=raw<(1<<(aw-1))))
       nxt=raw&((1<<aw)-1)
      acc=nxt;sticky|=err
     result.append(acc);ovbits|=sticky<<(r*n+c)
   f.write(f'{ident:x} {pack(a,w):x} {pack(b,w):x} {pack(result,aw):x} {ovbits:x}\n')
 if fmt<4 and not args.smoke:assert all(len(c)==65536 for c in coverage),(name,[len(c) for c in coverage])
 dut_sources=[str(p) for p in sources]+[str(ROOT/'RTL/systolic_matmul.v')]
 matrix_sources=dut_sources
 matrix_bench=ROOT/'Test_Bench/matrix_tb.sv'
 if args.netlist and args.netlist_top=='array':
  matrix_sources=[str(args.netlist)]
  # Flattened synthesis may remove unused internal debug nets. Check all
  # architectural ports/timing; the RTL run separately checks internal tokens.
  text=matrix_bench.read_text().replace(' || dut.cell_valid!==0','')
  start=text.index('    if(dut.cell_valid!==valid_mask')
  end=text.index('    if(done !==',start)
  text=text[:start]+text[end:]
  matrix_bench=out/'retimed_matrix_tb.sv';matrix_bench.write_text(text)
 stream_sources=[str(args.netlist)] if args.netlist and args.netlist_top=='stream' else dut_sources
 cmd=['iverilog','-g2012','-s','matrix_tb',*flags,f'-Pmatrix_tb.FORMAT={fmt}',f'-Pmatrix_tb.SIZE={size}',f'-Pmatrix_tb.TILE={tile}',f'-Pmatrix_tb.LAT={(4 if piped else 0)+(10 if fmt==4 else 6 if fmt==3 else 3)}',f'-Pmatrix_tb.VCD_CASES={args.vcd_cases}','-o',str(out/'array.vvp'),*matrix_sources,str(matrix_bench)]
 run_cmd(cmd,log)
 simulation=['vvp',str(out/'array.vvp'),f'+INPUT={vectors}',f'+OUTPUT={out/"results.txt"}']
 if not args.no_vcd:simulation.append(f'+VCD={out/"activity.vcd"}')
 run_cmd(simulation,log)
 completed=sum(1 for _ in (out/'results.txt').open());assert completed==len(matrices)
 # Exercise overlapped frames and a one-cycle bubble between input bursts.
 stream_cmd=['iverilog','-g2012','-s','stream_tb',*flags,*(['-DRETIMED_NETLIST'] if args.netlist and args.netlist_top=='stream' else []),
  f'-Pstream_tb.FORMAT={fmt}',f'-Pstream_tb.SIZE={size}',f'-Pstream_tb.TILE={tile}',
  f'-Pstream_tb.LAT={(4 if piped else 0)+(10 if fmt==4 else 6 if fmt==3 else 3)}',f'-Pstream_tb.CASES={len(matrices)}',
  '-o',str(out/'stream.vvp'),*stream_sources,str(ROOT/'Test_Bench/stream_tb.sv')]
 run_cmd(stream_cmd,log)
 stream_sim=['vvp',str(out/'stream.vvp'),f'+INPUT={vectors}']
 if not args.no_vcd:stream_sim.append(f'+VCD={out/"stream_activity.vcd"}')
 run_cmd(stream_sim,log)

 result=dict(job=(name+'_'+args.netlist_top if args.netlist else name),design=design,tile_rows=size,tile_cols=size,scalar_rows=n,scalar_cols=n,processing_elements=n*n,format=FORMATS[fmt],status='passed',matrices=completed,mac_updates=operations,unique_operand_pairs=len(pairs),exhaustive_pairs_per_region=json.dumps([len(c) for c in coverage]),coverage='smoke' if args.smoke else 'exhaustive 8-bit pairs per region across spatial PEs' if fmt<4 else 'FP32 corners and sampled matrices',reference='isolated matching RTL multiplier + independent exact-integer RNE accumulation model',clock_period_ns=1,frame_cycles_after_start=2*n+(n-1)*(5 if fmt==4 else 1)+((4 if piped else 0)+(10 if fmt==4 else 6 if fmt==3 else 3)),vcd_cases=min(args.vcd_cases,len(matrices)),vcd_scope='boundary of systolic_matmul',vcd_file=str(out/'activity.vcd') if not args.no_vcd else '',seconds=round(time.monotonic()-started,3),seed=args.seed)
 result.update(stream_status='passed',stream_frame_interval_cycles=n,stream_accumulator_contexts=(5 if fmt==4 else 1),
  stream_peak_mac_per_cycle=n*n,stream_peak_gmac_s_at_1ghz=n*n,
  stream_measured_mac_per_cycle=len(matrices)*n**3/(math.ceil(len(matrices)/(5 if fmt==4 else 1))*n*(5 if fmt==4 else 1)+2*n-2+((4 if piped else 0)+(10 if fmt==4 else 6 if fmt==3 else 3))),
  arithmetic_policy='operand-selected FP32 TEP in parallel arrays; small-format exact products unchanged')
 if any(digest(Path(p))!=h for p,h in source_hashes.items()):
  raise RuntimeError('Sources changed during simulation; rerun before using results')
 manifest=dict(result=result,sources=source_hashes,vectors_sha256=digest(vectors))
 if not args.no_vcd:
  manifest['vcd_sha256']=digest(out/'activity.vcd')
  manifest['stream_vcd_sha256']=digest(out/'stream_activity.vcd')
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
 if not args.keep_traces:
  for f in [ref_input,ref_output,vectors,out/'results.txt']:f.unlink()
 return result

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--design',choices=['all',*DESIGNS],default='all')
 ap.add_argument('--size',type=int,help='MAC tile rows/columns; omit to run all requested sizes')
 ap.add_argument('--format',choices=['all',*FORMATS],default='all')
 ap.add_argument('--jobs',type=int,default=5)
 ap.add_argument('--fp32-pairs',type=int,default=65536,help='Minimum random FP32 MAC updates per configuration, plus corners')
 ap.add_argument('--random-matrices',type=int,default=16)
 ap.add_argument('--seed',type=int,default=20261110)
 ap.add_argument('--smoke',action='store_true',help='Directed/corner/random matrices; skip exhaustive 8-bit coverage')
 ap.add_argument('--vcd-cases',type=int,default=8,help='Capture first N complete matrices, plus reset prelude; bound disk use')
 ap.add_argument('--netlist',type=Path,help='Verify one elaborated/retimed netlist against the same arithmetic oracle')
 ap.add_argument('--netlist-top',choices=['array','stream'],default='stream')
 ap.add_argument('--no-vcd',action='store_true');ap.add_argument('--keep-traces',action='store_true')
 args=ap.parse_args()
 if args.netlist:
  args.netlist=args.netlist.resolve()
  if args.design=='all' or args.size is None or args.format=='all':ap.error('--netlist requires one design, size and format')
 if min(args.jobs,args.fp32_pairs,args.random_matrices,args.vcd_cases)<1:ap.error('Counts must be positive')
 designs=list(DESIGNS) if args.design=='all' else [args.design]
 jobs=[]
 for d in designs:
  sizes=DESIGNS[d][3] if args.size is None else [args.size]
  if any(s not in DESIGNS[d][3] for s in sizes):ap.error(f'Invalid size for {d}: choose {DESIGNS[d][3]}')
  jobs +=[(d,s,f) for s in sizes for f in (range(5) if args.format=='all' else [FORMATS.index(args.format)])]
 results=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:
  future_map={pool.submit(test,j,args):j for j in jobs}
  for future in concurrent.futures.as_completed(future_map):
   job=future_map[future]
   try:r=future.result()
   except Exception as e:r=dict(job=str(job),status='FAILED',error=str(e));print('FAILED',job,str(e),flush=True)
   else:print('PASSED',r['job'],'matrices=',r['matrices'],'updates=',r['mac_updates'],'stream MAC/cyc=',round(r['stream_measured_mac_per_cycle'],3),'peak GMAC/s @ simulated 1GHz=',r['stream_peak_gmac_s_at_1ghz'],flush=True)
   results.append(r)
 path=ROOT/'Results_Analysis';path.mkdir(exist_ok=True)
 # Preserve jobs from earlier invocations; key includes smoke/full mode below.
 dest=path/('retimed_comparison.csv' if args.netlist else 'systolic_smoke_comparison.csv' if args.smoke else 'systolic_comparison.csv')
 update_comparison(dest,results,kind='simulation')
 (path/('latest_retimed_run.json' if args.netlist else 'latest_smoke_run.json' if args.smoke else 'latest_run.json')).write_text(json.dumps(results,indent=2)+'\n')
 if not args.netlist and not args.smoke and not args.no_vcd:
  activity={}
  for manifest_path in sorted((ROOT/'build').glob('*/manifest.json')):
   m=json.loads(manifest_path.read_text());r=m['result']
   if r.get('status')!='passed' or r.get('coverage')=='smoke':continue
   if any(not Path(p).is_file() or digest(Path(p))!=h for p,h in m['sources'].items()):continue
   for prefix,filename,key,scope in [('array','activity.vcd','vcd_sha256','matrix_tb/dut'),
                                   ('stream','stream_activity.vcd','stream_vcd_sha256','stream_tb/dut')]:
    vcd=manifest_path.parent/filename
    if vcd.is_file() and m.get(key)==digest(vcd):
     activity[f'{prefix}_{r["job"]}']={'path':str(vcd.resolve()),'scope':scope}
  activity_path=path/'openroad_activity_map.json'
  activity_path.write_text(json.dumps(activity,indent=2)+'\n')
  print('Validated OpenROAD activity map:',activity_path)
 print('Results:',dest)
 raise SystemExit(int(any(r['status']!='passed' for r in results)))
if __name__=='__main__':main()
