#!/usr/bin/env python3
"""Package all existing MAC configurations for Genus without changing source RTL."""
import concurrent.futures, hashlib, importlib.util, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'Accelerator/MAC'))
import run_mac_testbenches as mac

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4194304),b''):h.update(b)
 return h.hexdigest()

def strip_checks(text):
 # These source initial blocks contain parameter assertions only. Remove them
 # for ASIC elaboration; reject any other initialization rather than dropping it.
 pattern=r'\binitial\s+begin\b'
 while (m:=re.search(pattern,text)):
  depth=1;end=None
  for t in re.finditer(r'\bbegin\b|\bend\b',text[m.end():]):
   depth+=1 if t.group()=='begin' else -1
   if depth==0:end=m.end()+t.end();break
  if end is None:raise ValueError('Unbalanced initial block')
  block=text[m.start():end]
  if '$fatal' not in block or '<=' in block:raise ValueError('Non-assertion initial block')
  text=text[:m.start()]+text[end:]
 return text

def build(job):
 design,fmt,local=job
 folder,lanes,piped=mac.DESIGNS[design]
 label=folder.replace('RTL_','MAC_',1)+'_'+['Unsigned_int','Signed_int','Fixed_point','FP8_E4M3','Floating_point'][fmt]+'_'+('local' if local else 'external')
 name=f'{design}_{mac.FORMATS[fmt]}_'+('local' if local else 'external')
 sources=sorted((ROOT/'Accelerator'/folder).glob('*.v'))+sorted((ROOT/'Accelerator/MAC/RTL').glob('*.v'))
 with tempfile.TemporaryDirectory(prefix='mac_bundle_') as tmp:
  tmp=Path(tmp);pre=tmp/'pre.v'
  cmd=['iverilog','-g2012','-E','-o',str(pre)]
  if lanes==4:cmd+=['-DMAC_QUAD']
  if piped:cmd+=['-DMAC_PIPE']
  subprocess.run(cmd+[str(p) for p in sources],check=True,capture_output=True)
  text=strip_checks(pre.read_text())
  # Fix package defaults while retaining all original ports and arithmetic.
  text=text.replace('parameter FORMAT=0, WIDTH=(FORMAT==4?32:8), DEC_POINT_POS=4,',f'parameter FORMAT={fmt}, WIDTH=(FORMAT==4?32:8), DEC_POINT_POS=4,')
  text=text.replace('parameter LANES=1, MAX_TERMS=256, LOCAL_ACCUM=1,',f'parameter LANES={lanes}, MAX_TERMS=256, LOCAL_ACCUM={local},')
  pre.write_text(text)
  dest=OUT/'rtl'/label/(label+'.v');dest.parent.mkdir(parents=True,exist_ok=True)
  # Elaborate parameters and lower processes to portable Verilog-2005 RTL.
  # Preserve the dut instance boundary for the existing port-level VCDs.
  script=f'read_verilog -sv {pre}; hierarchy -check -top accelerator_mac; proc; check -assert; rename accelerator_mac {label}; write_verilog -noattr {dest}'
  run=subprocess.run(['yosys','-Q','-T','-p',script],capture_output=True,text=True)
  if run.returncode:raise RuntimeError(label+'\n'+run.stderr[-3000:])
  # Uniquely namespace helper modules in every self-contained bundle.
  text=dest.read_text();mods=re.findall(r'\bmodule\s+(\\\S+|\w+)',text)
  mapping={m:label+'__helper_'+str(i) for i,m in enumerate(mods) if m!=label}
  text=re.sub(r'\\\S+|\b[A-Za-z_][A-Za-z0-9_$]*\b',lambda m:mapping.get(m.group(),m.group()),text)
  dest.write_text(text)
  subprocess.run(['iverilog','-g2005','-s',label,'-o',str(tmp/'check'),str(dest)],check=True,capture_output=True)
  sdc=OUT/'constraints'/label/(label+'.sdc');sdc.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(ROOT/'genus_cadence/multiplier/constraints/RTL_base_Floating_point/RTL_base_Floating_point.sdc',sdc)
  activity=ROOT/'Accelerator/MAC/build'/name/'activity.vcd'
  provenance=activity.with_name('activity_manifest.json')
  record=json.loads(provenance.read_text())
  assert record.get('clock_period_ns')==1.0,name+' regenerate VCD at 1 ns before packaging'
  assert digest(activity)==record['vcd_sha256'],name+' VCD hash mismatch'
  for p in sources:
   key=str(p);expected=record['sources'].get(key)
   if expected is None:
    expected=next((h for k,h in record['sources'].items() if k.endswith(str(p.relative_to(ROOT)))),None)
   assert expected==digest(p),name+' stale source '+str(p)
  vcd=OUT/'vcd'/label/(label+'.vcd');vcd.parent.mkdir(parents=True,exist_ok=True)
  subprocess.run(['cp','--reflink=auto','--preserve=timestamps','--',str(activity),str(vcd)],check=True)
  assert digest(vcd)==record['vcd_sha256']
  return dict(design=label,job=name,rtl=str(dest.relative_to(OUT)),rtl_sha256=digest(dest),constraints=str(sdc.relative_to(OUT)),vcd=str(vcd.relative_to(OUT)),vcd_sha256=record['vcd_sha256'],source_sha256={str(p.relative_to(ROOT)):digest(p) for p in sources},clock_period_ns=record['clock_period_ns'],vcd_scope='mac_tb.dut',vcd_dump_depth=1,validation='Yosys hierarchy/process/check and standalone Verilog-2005 elaboration passed',activity_note='Original source simulation; top-level MAC signals only. Internal cells require propagated/estimated activity; check Genus annotation coverage.')

if __name__=='__main__':
 jobs=[(d,f,l) for d in mac.DESIGNS for f in range(5) for l in (1,0)]
 rows=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  for r in pool.map(build,jobs):rows.append(r);print(r['design'],flush=True)
 (OUT/'manifest.json').write_text(json.dumps(dict(configurations=rows),indent=2)+'\n')
 print('Packaged',len(rows),'configurations')
