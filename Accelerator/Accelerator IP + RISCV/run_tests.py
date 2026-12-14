#!/usr/bin/env python3
"""Accelerator MMIO + real PicoRV32 firmware integration regression.
Default: exhaustive 8-bit operand pairs across spatial PEs; FP32 corners/samples.
SoC firmware runs a bounded representative subset; --smoke shortens core tests.
"""
import argparse,concurrent.futures,csv,hashlib,json,re,shutil,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parent
ACC=ROOT.parent
sys.path.insert(0,str(ACC/'Systollic_Array'))
import run_systolic_testbenches as array
model=array.model

def run(cmd,log):
 with log.open('a') as f:p=subprocess.run([str(x) for x in cmd],stdout=f,stderr=subprocess.STDOUT)
 if p.returncode:raise RuntimeError(f'Command failed ({p.returncode}): see {log}')

def vectors(job,args,out,log):
 design,size,fmt=job;folder,tile,piped,_=array.DESIGNS[design];n=size*tile
 matrices=array.dataset(fmt,n,tile,args);w=32 if fmt==4 else 8;pw=w if fmt>=3 else 16;aw=32 if fmt>=3 else 24
 sources=sorted((ACC/folder).glob('*.v'))+sorted((ACC/'MAC/RTL').glob('*.v'))
 flags=['-DMAC_QUAD','-DMAC_PIPE'] if piped else []
 pairs=sorted({(a[r*n+k],b[k*n+c]) for a,b,_ in matrices for r in range(n) for c in range(n) for k in range(n)})
 inp=out/'pairs.txt';products=out/'products.txt';ref=out/'reference.sv'
 inp.write_text(''.join(f'{a:x} {b:x}\n' for a,b in pairs));ref.write_text(array.reference_bench(design,fmt))
 run(['iverilog','-g2012','-s','reference_tb',*flags,'-o',out/'ref.vvp',*sources,ref],log)
 run(['vvp',out/'ref.vvp',f'+INPUT={inp}',f'+OUTPUT={products}'],log)
 lines=products.read_text().splitlines()
 if len(lines)!=len(pairs):raise RuntimeError('Reference count mismatch')
 lookup={pair:tuple(int(v,16) for v in line.split()) for pair,line in zip(pairs,lines)}
 file=out/'matrices.txt';soc=[];coverage=[set() for _ in range(tile*tile)]
 with file.open('w') as f:
  for ident,(a,b,kind) in enumerate(matrices):
   c=[];ov=0
   for r in range(n):
    for col in range(n):
     region=(r%tile)*tile+col%tile;acc=0;sticky=0
     for k in range(n):
      aa,bb=a[r*n+k],b[k*n+col];p=lookup[(aa,bb)][region]
      if kind=='exhaustive':coverage[region].add((aa<<8)|bb)
      if fmt>=3:
       p=model.fp8(p) if fmt==3 else p
       nxt=model.add(acc,p)
       sticky|=int(nxt&0x7fffffff==0x7f800000 and (acc>>23)&255!=255 and (p>>23)&255!=255)
      else:
       p=p if fmt==0 else model.signed(p,pw)
       raw=(acc if fmt==0 else model.signed(acc,aw))+p
       sticky|=int(raw>=(1<<aw) if fmt==0 else not (-(1<<(aw-1))<=raw<(1<<(aw-1))))
       nxt=raw&((1<<aw)-1)
      acc=nxt
     c.append(acc);ov|=sticky<<(r*n+col)
   f.write(f'{ident:x} {array.pack(a,w):x} {array.pack(b,w):x} {array.pack(c,aw):x} {ov:x}\n')
   if len(soc)<args.soc_cases:
    words=[(model.signed(v,aw)&0xffffffff) if fmt in (1,2) else v for v in c]
    soc.append(a+b+words+[(ov>>i)&1 for i in range(n*n)])
 if fmt<4 and not args.smoke and any(len(c)!=65536 for c in coverage):raise RuntimeError('Exhaustive coverage missing')
 return sources,flags,file,soc,len(matrices),[len(c) for c in coverage]

def firmware(rows,n,out,args,log):
 # 16KiB control RAM: bound embedded test data, leave code and stack space.
 count=min(len(rows),max(1,11000//(16*n*n)))
 rows=rows[:count]
 (out/'vectors.h').write_text(f'#define ELEMENTS {n*n}\n#define TEST_COUNT {count}\nstatic const unsigned vectors[TEST_COUNT][4*ELEMENTS]={{\n'+',\n'.join('{'+','.join(f'0x{v:08x}u' for v in row)+'}' for row in rows)+'\n};\n')
 prefix=args.toolchain_prefix
 run([prefix+'gcc','-march=rv32i','-mabi=ilp32','-O2','-ffreestanding','-nostdlib',
      '-msmall-data-limit=0','-mno-relax','-Wl,--build-id=none','-T',ROOT/'Software/link.ld',
      '-I',out,'-I',ROOT/'Software',ROOT/'Software/start.S',ROOT/'Software/test_main.c','-o',out/'firmware.elf'],log)
 run([prefix+'objcopy','-O','binary',out/'firmware.elf',out/'firmware.bin'],log)
 data=(out/'firmware.bin').read_bytes();data+=bytes((-len(data))%4)
 words=[int.from_bytes(data[i:i+4],'little') for i in range(0,len(data),4)]
 if len(words)>4096:raise RuntimeError('Firmware exceeds RAM')
 words.extend([0]*(4096-len(words)))
 path=out/'firmware.hex';path.write_text(''.join(f'{v:08x}\n' for v in words));return path,count

def test(job,args):
 start=time.monotonic();design,size,fmt=job;_,tile,piped,_=array.DESIGNS[design];n=size*tile
 name=f'{design}_{size}x{size}_{array.FORMATS[fmt]}'
 out=ROOT/'build'/('smoke' if args.smoke else 'full')/name;out.mkdir(parents=True,exist_ok=True)
 log=out/'run.log';log.write_text('')
 sources,flags,vectors_file,rows,count,coverage=vectors(job,args,out,log)
 sources += [ACC/'Systollic_Array/RTL/systolic_matmul.v',ROOT/'RTL/accelerator_stream_array.v',ROOT/'RTL/accelerator_core.v']
 compiled_hashes={str(p):array.digest(p) for p in sources+[ROOT/'RTL/accelerator_picorv32.v',ROOT/'vendor/picorv32/picorv32.v']}
 params=[f'-Paccelerator_tb.FORMAT={fmt}',f'-Paccelerator_tb.SIZE={size}',f'-Paccelerator_tb.TILE={tile}']
 run(['iverilog','-g2012','-s','accelerator_tb',*flags,*params,'-o',out/'core.vvp',*sources,ROOT/'Test_Bench/accelerator_tb.sv'],log)
 run(['vvp',out/'core.vvp',f'+INPUT={vectors_file}',f'+VCD={out/"core.vcd"}'],log)
 matches=re.findall(r'PASS accelerator: (\d+) matrices',log.read_text())
 if matches!=[str(count)]:raise RuntimeError(f'Core completed count mismatch: {matches} expected {count}')
 image,soc_count=firmware(rows,n,out,args,log)
 soc_sources=sources+[ROOT/'RTL/accelerator_picorv32.v',ROOT/'vendor/picorv32/picorv32.v']
 params=[f'-Psoc_tb.FORMAT={fmt}',f'-Psoc_tb.SIZE={size}',f'-Psoc_tb.TILE={tile}']
 run(['iverilog','-g2012','-s','soc_tb',*flags,*params,'-o',out/'soc.vvp',*soc_sources,ROOT/'Test_Bench/soc_tb.sv'],log)
 run(['vvp',out/'soc.vvp',f'+FIRMWARE={image}',f'+VCD={out/"soc.vcd"}'],log)
 if any(array.digest(Path(p))!=h for p,h in compiled_hashes.items()):raise RuntimeError('RTL changed during regression; rerun with stable sources')
 hashes={str(p.relative_to(ACC.parent)):array.digest(p) for p in soc_sources+list((ROOT/'Software').glob('*'))+list((ROOT/'Test_Bench').glob('*'))+[ROOT/'run_tests.py',Path(array.__file__),Path(model.__file__)]}
 result=dict(job=name,status='passed',design=design,tile_rows=size,scalar_n=n,format=array.FORMATS[fmt],
 array_interface='completed systolic_stream' if fmt<4 else 'existing systolic_matmul',native_accumulator_bits=(32 if fmt>=3 else 16+(n-1).bit_length()),expected_busy_cycles=(3*n-1+(4 if piped else 0)+(6 if fmt==3 else 3)) if fmt<4 else None,
 core_matrices=count,core_mac_updates=count*n**3,soc_matrices=soc_count,coverage='smoke' if args.smoke else '8-bit exhaustive operand pairs per region; FP32 corners and samples',
 exhaustive_pairs_per_region=json.dumps(coverage),clock_period_ns=1,seconds=round(time.monotonic()-start,3),core_vcd=str(out/'core.vcd'),soc_vcd=str(out/'soc.vcd'))
 (out/'manifest.json').write_text(json.dumps(dict(result=result,configuration=vars(args),sources=hashes,firmware_sha256=array.digest(image),vectors_sha256=array.digest(vectors_file),vcd_sha256={x:array.digest(out/x) for x in ['core.vcd','soc.vcd']}),indent=2)+'\n')
 if not args.keep_traces:
  for path in [vectors_file,out/'pairs.txt',out/'products.txt']:path.unlink()
 return result

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--design',choices=['all',*array.DESIGNS],default='all')
 ap.add_argument('--size',type=int)
 ap.add_argument('--format',choices=['non-fp32','all',*array.FORMATS],default='non-fp32')
 ap.add_argument('--jobs',type=int,default=18)
 ap.add_argument('--smoke',action='store_true')
 ap.add_argument('--fp32-pairs',type=int,default=65536)
 ap.add_argument('--random-matrices',type=int,default=16)
 ap.add_argument('--soc-cases',type=int,default=8,help='Representative firmware cases, bounded by 16KiB RAM')
 ap.add_argument('--seed',type=int,default=20261110)
 ap.add_argument('--toolchain-prefix',default='riscv64-unknown-elf-')
 ap.add_argument('--keep-traces',action='store_true')
 args=ap.parse_args()
 if min(args.jobs,args.fp32_pairs,args.random_matrices,args.soc_cases)<1:ap.error('Counts must be positive')
 for tool in ['iverilog','vvp',args.toolchain_prefix+'gcc',args.toolchain_prefix+'objcopy']:
  if not shutil.which(tool):ap.error(f'Missing tool {tool}')
 boundary=ROOT/'build'/'control_boundary';boundary.mkdir(parents=True,exist_ok=True)
 boundary_log=boundary/'run.log';boundary_log.write_text('')
 run(['iverilog','-g2012','-s','control_boundary_tb','-o',boundary/'test.vvp',ROOT/'RTL/accelerator_core.v',ROOT/'Test_Bench/control_boundary_tb.sv'],boundary_log)
 run(['vvp',boundary/'test.vvp'],boundary_log)
 print('PASS control boundary races',flush=True)
 jobs=[]
 for d in array.DESIGNS if args.design=='all' else [args.design]:
  sizes=array.DESIGNS[d][3] if args.size is None else [args.size]
  if any(s not in array.DESIGNS[d][3] for s in sizes):ap.error(f'Invalid size for {d}')
  jobs += [(d,s,f) for s in sizes for f in (range(4) if args.format=='non-fp32' else range(5) if args.format=='all' else [array.FORMATS.index(args.format)])]
 results=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:
  pending={pool.submit(test,j,args):j for j in jobs}
  for future in concurrent.futures.as_completed(pending):
   try:r=future.result()
   except Exception as e:r=dict(job=str(pending[future]),status='FAILED',error=str(e))
   results.append(r);print(r,flush=True)
 (ROOT/'Results_Analysis').mkdir(parents=True,exist_ok=True)
 dest=ROOT/'Results_Analysis'/('smoke_comparison.csv' if args.smoke else 'comparison.csv')
 from comparison_store import update_comparison
 update_comparison(dest,results,kind='simulation')
 (dest.with_suffix('.json')).write_text(json.dumps(results,indent=2)+'\n')
 print('Results:',dest)
 return int(any(r['status']!='passed' for r in results))
if __name__=='__main__':raise SystemExit(main())
