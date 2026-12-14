import concurrent.futures,json,random,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2];out=root/'genus_cadence/MAC';m=json.loads((out/'manifest.json').read_text())
def run(r):
 with tempfile.TemporaryDirectory(prefix='mac_equiv_') as t:
  t=Path(t);parts=r['job'].split('_');fmt=['unsigned','signed','fixed','fp8','fp32'].index(parts[-2]);lanes=4 if 'four-computation' in r['job'] else 1
  local=int(parts[-1]=='local');piped='pipeline' in r['job'];w=32 if fmt==4 else 8;aw=32 if fmt>=3 else 24;rng=random.Random(123)
  rows=['1 0 0 0 0 0 0']*3
  for i in range(256):rows.append(' '.join(f'{x:x}' for x in [int(i==97),rng.getrandbits(lanes),(1<<lanes)-1 if i%16==0 else 0,(1<<lanes)-1 if i%16==15 else 0,rng.getrandbits(w*lanes),rng.getrandbits(w*lanes),rng.getrandbits(aw*lanes)]))
  rows+=['0 0 0 0 0 0 0']*8;(t/'vectors').write_text('\n'.join(rows)+'\n')
  original=(root/'Accelerator/MAC/Test_Bench/mac_tb.sv').read_text()
  for mode in ['source','bundle']:
   tb=t/(mode+'.sv');tb.write_text(original if mode=='source' else original.replace('accelerator_mac #',r['design']+' #'))
   cmd=['iverilog','-g2012','-s','mac_tb',f'-Pmac_tb.FORMAT={fmt}',f'-Pmac_tb.LANES={lanes}',f'-Pmac_tb.LOCAL_ACCUM={local}','-o',str(t/mode)]
   if mode=='source':
    if lanes==4:cmd+=['-DMAC_QUAD']
    if piped:cmd+=['-DMAC_PIPE']
    cmd +=[str(root/s) for s in r['source_sha256']]
   else:cmd+=[str(out/r['rtl'])]
   subprocess.run(cmd+[str(tb)],check=True,capture_output=True)
   subprocess.run(['vvp',str(t/mode),'+INPUT='+str(t/'vectors'),'+OUTPUT='+str(t/(mode+'.trace'))],check=True,capture_output=True)
  assert (t/'source.trace').read_bytes()==(t/'bundle.trace').read_bytes(),r['design']
 return r['design']
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as p:
 done=list(p.map(run,m['configurations']))
for r in m['configurations']:r['functional_validation']='Source vs bundled RTL: bit-identical 267-cycle traces, deterministic independent lane operands, bubbles, clear/last, mid-stream reset and pipeline drain'
(out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
print('All',len(done),'source/bundle trace comparisons passed')
