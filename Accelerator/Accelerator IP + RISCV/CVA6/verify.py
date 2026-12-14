#!/usr/bin/env python3
"""Validate independent reference arithmetic, result provenance and measured configurations."""
import csv,ctypes,hashlib,json,re,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
SYSTEM=HERE.parent
sys.path.insert(0,str(SYSTEM/'Inference'))
import run_estimates as reference

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 out=HERE/'Results';lib=out/'native_reference.so'
 subprocess.run(['cc','-shared','-fPIC','-O2',str(HERE/'Software/software_mac.c'),'-o',str(lib)],check=True)
 native=ctypes.CDLL(str(lib));prod=native.exact_fp8_product
 prod.argtypes=[ctypes.c_uint32,ctypes.c_uint32];prod.restype=ctypes.c_uint32
 dot=native.exact_dot;ptr=ctypes.POINTER(ctypes.c_uint32)
 dot.argtypes=[ptr,ptr,ctypes.c_int,ctypes.c_int,ctypes.c_int];dot.restype=ctypes.c_uint32
 table=reference.exact_fp8_table();a=ctypes.c_uint32();b=ctypes.c_uint32()
 checks=0
 for x in range(256):
  a.value=x
  for y in range(256):
   b.value=y
   if prod(x,y)!=int(table[x,y]):raise RuntimeError(f'FP8 reference mismatch: {x},{y}')
   for mode in range(3):
    sx=x-256 if x>=128 and mode else x;sy=y-256 if y>=128 and mode else y
    expected=sx*sy
    if mode==2:expected>>=4
    if dot(ctypes.byref(a),ctypes.byref(b),1,1,mode)!=(expected&0xffffffff):raise RuntimeError(f'Integer reference mismatch: {mode},{x},{y}')
   checks+=4
 rows=list(csv.DictReader((out/'kernel_cycles.csv').open()))
 configs={(r['design'],int(r['size']),r['format']) for r in rows}
 expected={(d,s,m) for d,ss in [('proposed',[2,4,8]),('four-regions',[2,4,8]),('four-computation-pipeline',[1,2,4])] for s in ss for m in ['uint8','int8','fixed8','fp8']}
 if configs!=expected or len(rows)!=36:raise RuntimeError('Missing/duplicate kernel configurations')
 previous={(r['design'],r['size'],r['format']):r for r in csv.DictReader((out/'before_audit/kernel_cycles.csv').open())}
 builds={};cpu_equivalent={};matrices=0
 for r in rows:
  old=previous[(r['design'],r['size'],r['format'])]
  for key in ['cpu_cycles','accelerated_cycles','cpu_instructions','accelerated_instructions','firmware_sha256','cpu_firmware_sha256']:
   if r[key]!=old[key]:raise RuntimeError('Audit changed firmware or measured performance: '+key)
  if int(r['native_launches'])!=8 or int(r['native_completions'])!=8:raise RuntimeError('Missing actual accelerator activity')
  expected_busy=3*int(r['n'])-1+(7 if r['design']=='four-computation-pipeline' else 3)+(3 if r['format']=='fp8' else 0)
  if int(r['native_busy_cycles_per_matrix'])!=expected_busy:raise RuntimeError('Incorrect native compute latency')
  base=HERE/'build'/f"{r['design']}_{r['size']}";measurement=json.loads((base/r['format']/'result.json').read_text())
  build=builds.setdefault(str(base),json.loads((base/'build.json').read_text()))
  if build['signature']!=r['build_signature']:raise RuntimeError('Build signature mismatch')
  folders={'proposed':'RTL_proposed_Approx_t','four-regions':'RTL_proposed_Approx_t_Parallel_four_regions','four-computation-pipeline':'RTL_proposed_Approx_t_prallel_four_computation_pipeline'}
  compiled=build['identity']['sources']
  if not any('/'+folders[r['design']]+'/' in p for p in compiled):raise RuntimeError('Requested multiplier family missing from build')
  if any('/'+v+'/' in p for f,v in folders.items() if f!=r['design'] for p in compiled):raise RuntimeError('Wrong multiplier family in build')
  if any(sha(Path(p))!=v for p,v in build['identity']['sources'].items()):raise RuntimeError('Source changed after build')
  for kind,key,cycles_key,inst_key in [('cpu','cpu_firmware_sha256','cpu_cycles','cpu_instructions'),('accelerated','firmware_sha256','accelerated_cycles','accelerated_instructions')]:
   p=base/r['format']/kind
   if sha(p/'firmware.bin')!=r[key]:raise RuntimeError('Firmware checksum mismatch')
   text=(p/'run.log').read_text()
   m=re.findall(r'MEASURED cycles=(\d+) instructions=(\d+)',text)
   if len(m)!=1 or tuple(map(int,m[0]))!=(int(r[cycles_key]),int(r[inst_key])) or 'PASS CVA6 firmware: code=1' not in text:raise RuntimeError('Measurement/log mismatch')
   if int(r[inst_key])<=0 or int(r[cycles_key])<=0:raise RuntimeError('Invalid CSR counts')
   if kind=='cpu':
    asm=subprocess.check_output(['riscv64-unknown-elf-objdump','-d',str(p/'firmware.elf')],text=True)
    if not re.search(r'\bmulw?\b',asm):raise RuntimeError('Native hardware multiply missing')
   matrices+=int(r['cases'])
  k=(r['n'],r['format']);v=(r['cpu_cycles'],r['cpu_instructions'],r['cpu_firmware_sha256'])
  if k in cpu_equivalent and cpu_equivalent[k]!=v:raise RuntimeError('CPU baseline differs across arithmetic families')
  cpu_equivalent[k]=v
  if abs(float(r['speedup'])-int(r['cpu_cycles'])/int(r['accelerated_cycles']))>1e-10:raise RuntimeError('Speedup ratio mismatch')
 estimates=list(csv.DictReader((out/'inference_estimates.csv').open()))
 if len(estimates)!=369:raise RuntimeError('Expected 41 accepted saved selections x3 sizes x3 scenarios')
 for r in estimates:
  if not 0<=float(r['selected_macs'])<=float(r['total_macs']):raise RuntimeError('Invalid selected MAC count')
  cpu=float(r['estimated_cpu_seconds']);hybrid=float(r['estimated_shared_1ghz_hybrid_seconds'])
  if not 0<hybrid or abs(cpu/hybrid-float(r['estimated_shared_1ghz_speedup']))>1e-9:raise RuntimeError('Projection ratio mismatch')
  if r['model_specific_latency_measured']!='False' or r['accelerator_ghz_assumed']!='1':raise RuntimeError('Unsupported workload/frequency claim')
 record=dict(status='PASS',arithmetic_operand_pairs_checked_per_format=65536,total_reference_product_checks=checks,kernel_configurations=len(rows),validated_matrices=matrices,builds=len(builds),unique_cpu_baselines=len(cpu_equivalent),inference_estimate_rows=len(estimates),native_multiply_instructions_verified=True,nonintrusive_audit_preserved_all_original_cycles_and_firmware=True,native_compute_and_polling_observed=True,all_build_sources_and_firmware_hashes_verified=True,source_sha256={str(p.relative_to(SYSTEM)):sha(p) for p in [HERE/'run.py',HERE/'project_inference.py',Path(__file__),*sorted((HERE/'Software').glob('*'))]},artifact_sha256={p.name:sha(p) for p in [out/'kernel_cycles.csv',out/'inference_estimates.csv',out/'methodology.json']})
 (out/'verification.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({k:v for k,v in record.items() if not isinstance(v,dict)},indent=2))
if __name__=='__main__':main()
