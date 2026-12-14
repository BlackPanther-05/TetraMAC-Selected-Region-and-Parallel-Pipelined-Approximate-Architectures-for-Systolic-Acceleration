"""Systolic adapters for the existing routed DSP-free implementation engine."""
import hashlib,json,math,sys
from pathlib import Path
from run_systolic_testbenches import ROOT,ACC,DESIGNS,FORMATS,digest
sys.path.insert(0,str(ACC/'MAC'))
from mac_fpga_support import engine,specialize
from fpga_activity import header,changes,expand
FPGA=ROOT/'FPGA'
INPUTS=['rst','start','matrix_a','matrix_b']
OUTPUTS=['ready','busy','done','matrix_c','overflow','alignment_error']
BOARDS=json.loads((FPGA/'boards.json').read_text())
_BASE_RUN=engine.run

def simulator_run(command,cwd,log,timeout):
 # Matrix assertions use SystemVerilog $fatal; compile the routed netlist and
 # generated bench explicitly in SV mode rather than relying on .v defaults.
 command=list(command)
 if Path(command[0]).name=='xvlog' and '--sv' not in command:command.insert(1,'--sv')
 return _BASE_RUN(command,cwd,log,timeout)

def initialize():
 engine.FPGA=FPGA;engine.BOARDS=BOARDS
 engine.wrapper=wrapper;engine.extract_inputs=extract_cycles;engine.gate_bench=gate_bench;engine.run=simulator_run

def make_spec(design,size,fmt):
 folder,tile,piped,_=DESIGNS[design];n=size*tile;w=32 if fmt==4 else 8;aw=32 if fmt>=3 else 24
 job=f'{design}_{size}x{size}_{FORMATS[fmt]}'
 prepared=FPGA/'generated'/job;prepared.mkdir(parents=True,exist_ok=True)
 mac=prepared/'accelerator_mac.v';mac.write_text(specialize((ACC/'MAC/RTL/accelerator_mac.v').read_text(),tile==2,piped))
 sources=sorted((ACC/folder).glob('*.v'))+[p for p in sorted((ACC/'MAC/RTL').glob('*.v')) if p.name!='accelerator_mac.v']+[mac,ROOT/'RTL/systolic_matmul.v']
 widths=dict(rst=1,start=1,matrix_a=n*n*w,matrix_b=n*n*w,ready=1,busy=1,done=1,matrix_c=n*n*aw,overflow=n*n,alignment_error=1)
 return dict(job=job,design=design,size=size,tile=tile,n=n,format=FORMATS[fmt],format_id=fmt,width=w,aw=aw,
  lanes=n*n,pipelined=piped,products_per_cycle=n*n,sources=sources,vcd=ROOT/'build'/job/'activity.vcd',
  ports=INPUTS,outputs=OUTPUTS,widths=widths,frame_cycles=3*n-1+(4 if piped else 0))

def validated_source(s,prior):
 p=ROOT/'build'/s['job'];manifest=p/'manifest.json'
 if not manifest.is_file() or not s['vcd'].is_file():raise ValueError(f'Run full VCD-enabled array testbench first: {s["job"]}')
 m=json.loads(manifest.read_text());row=prior.get(s['job'],{})
 if m['result']['job']!=s['job'] or m['result']['status']!='passed' or m['result']['coverage']=='smoke':raise ValueError('Full coverage passing validation is required')
 if row.get('status')!='passed' or row.get('vcd_file')!=str(s['vcd']):raise ValueError(f'Missing passing full-suite CSV row for {s["job"]}')
 for name,h in m['sources'].items():
  if not Path(name).is_file() or digest(Path(name))!=h:raise ValueError(f'Stale testbench activity after source change: {name}')
 expected=set(map(str,sorted((ACC/DESIGNS[s['design']][0]).glob('*.v'))+sorted((ACC/'MAC/RTL').glob('*.v'))+[ROOT/'RTL/systolic_matmul.v',ROOT/'Test_Bench/matrix_tb.sv',ROOT/'Test_Bench/stream_tb.sv']))
 if expected!=set(m['sources']):raise ValueError('Tested source set differs from current source set')
 if digest(s['vcd'])!=m['vcd_sha256']:raise ValueError('VCD hash mismatch')
 return m

def wrapper(s):
 widths=s['widths'];ports=s['ports'];outs=s['outputs']
 lines=['module fpga_top(input clk,',',\n'.join([f'input [{widths[p]-1}:0] {p}' for p in ports]+[f'output reg [{widths[p]-1}:0] {p}' for p in outs]),');']
 lines +=[f'reg [{widths[p]-1}:0] {p}_q;' for p in ports]
 lines +=[f'wire [{widths[p]-1}:0] {p}_native;' for p in outs]
 lines +=[f'systolic_matmul #(.FORMAT({s["format_id"]}),.WIDTH({s["width"]}),.SIZE({s["size"]}),.TILE({s["tile"]})) array(',
  '.clk(clk),'+','.join(f'.{p}({p}_q)' for p in ports)+','+','.join(f'.{p}({p}_native)' for p in outs)+');',
  'always @(posedge clk) begin']
 lines +=[f'{p}_q <= {p};' for p in ports]+[f'{p} <= {p}_native;' for p in outs]
 return '\n'.join(lines+['end','endmodule'])+'\n'

def extract_cycles(vcd,ports,output,limit=65536):
 """Preserve clocked resets/starts/idle cycles; crop only at a complete frame.

 The functional VCD's bounded capture is authoritative. Never synthesize new
 starts, interpolate identical cycles away, or continue beyond dump-off Xs.
 """
 output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
 required=set(ports+['clk','done','matrix_c','overflow'])
 with Path(vcd).open() as stream:
  signals,scale=header(stream)
  roots={s.path[:-1] for s in signals if s.path[-1]=='clk'}
  roots=[r for r in roots if required<={s.path[-1] for s in signals if s.path[:-1]==r}]
  preferred=[r for r in roots if r[-1]=='dut'];roots=preferred or roots
  if not roots:raise ValueError('Cannot identify systolic DUT waveform scope')
  root=min(roots,key=lambda r:(len(r),r));chosen={s.path[-1]:s for s in signals if s.path[:-1]==root and s.path[-1] in required}
  widths={p:chosen[p].width for p in ports};values={};previous='x';last_edge=None;periods=set();timestamp=None
  words=[];expected=[];last_complete=0;previous_done='0'
  def emit(t):
   nonlocal previous,last_edge,last_complete,previous_done
   clock=values.get(chosen['clk'].code,'x')
   if previous=='0' and clock=='1':
    if last_edge is not None:periods.add(t-last_edge)
    last_edge=t;bits=''
    for name in ports:
     value=expand(values.get(chosen[name].code,'x'),widths[name])
     if 'x' in value or 'z' in value:raise ValueError(f'Unknown source input {name} at {t}')
     bits+=value
    words.append(f'{int(bits,2):0{math.ceil(len(bits)/4)}x}')
    done=values.get(chosen['done'].code,'x')
    if done=='1':
     if previous_done=='1':raise ValueError('Functional done must be a single-cycle pulse')
     result=''
     for name in ['matrix_c','overflow']:
      v=expand(values.get(chosen[name].code,'x'),chosen[name].width)
      if 'x' in v or 'z' in v:raise ValueError('Unknown completed matrix output')
      result+=v
     expected.append(f'{int(result,2):x}');last_complete=len(words)
    previous_done=done
   previous=clock
  for t,code,value in changes(stream):
   if timestamp is not None and t!=timestamp:
    emit(timestamp)
    if len(words)>=limit:break
   timestamp=t
   if code is not None:values[code]=value
  else:
   if timestamp is not None and len(words)<limit:emit(timestamp)
 if not expected:raise ValueError('No complete matrix in captured prefix; increase --power-vectors or regenerate VCD')
 # Dropping the trailing partial frame prevents unvalidated extra work in drain.
 words=words[:last_complete]
 output.write_text('\n'.join(words)+'\n');output.with_name('expected_matrices.hex').write_text('\n'.join(expected)+'\n')
 result=dict(vectors=len(words),expected_matrices=len(expected),source_scope='/'.join(root),widths=widths,
  result_width=chosen['matrix_c'].width,overflow_width=chosen['overflow'].width,
  expected_matrices_sha256=digest(output.with_name('expected_matrices.hex')),
  source_vcd=str(Path(vcd).resolve()),source_timescale=scale,observed_period_ticks=sorted(periods),
  input_bits=sum(widths.values()),replay_policy='Every rising-edge snapshot including resets, starts and idle; truncated only after a fully recorded matrix completion')
 output.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n');return result

def gate_bench(s,period,metadata,activity):
 widths=s['widths'];ports=s['ports'];outs=s['outputs'];n=metadata['vectors'];frames=metadata['expected_matrices']
 if metadata['widths']!={p:widths[p] for p in ports}:raise ValueError('Replay input widths differ from selected array')
 warmup=math.ceil(100/period)+12;drain=s['frame_cycles']+16;bits=sum(widths[p] for p in ports)
 result_bits=widths['matrix_c']+widths['overflow']
 lines=['`timescale 1ns/1ps','module gate_tb;',f'localparam real PERIOD={period:.6f};','reg clk=0;always #(PERIOD/2.0) clk=~clk;']
 lines +=[f'reg [{widths[p]-1}:0] {p}={1 if p=="rst" else 0};' for p in ports]
 lines +=[f'wire [{widths[p]-1}:0] {p};' for p in outs]
 lines +=['fpga_top dut('+','.join(f'.{p}({p})' for p in ['clk']+ports+outs)+');',
  f'reg [{bits-1}:0] vectors[0:{n-1}];reg [{result_bits-1}:0] expected[0:{frames-1}];',
  'integer i,fd;integer completed=0;integer offered_starts=0;',
  f'always @(posedge clk) if($realtime>={warmup*period:.6f}) begin',
  " if(!rst && start===1'b1) offered_starts=offered_starts+1;",
  " if(alignment_error!==1'b0) $fatal(1,\"Routed wavefront alignment error\");",
  " if(done===1'b1) begin",
  f'  if(completed>={frames}) $fatal(1,"Unexpected extra completed matrix");',
  '  if({matrix_c,overflow}!==expected[completed]) $fatal(1,"Routed matrix/overflow mismatch frame=%0d",completed);',
  '  completed=completed+1;end','end','initial begin',
  '$readmemh("inputs.hex",vectors);$readmemh("expected_matrices.hex",expected);',
  f'repeat({warmup}) @(negedge clk);',f'for(i=0;i<{n};i=i+1) begin',
  ' {'+','.join(ports)+'}=vectors[i];@(negedge clk);end',
  f'rst=0;start=0;repeat({drain}) @(negedge clk);',
  f'if(completed!={frames}) $fatal(1,"Missing routed matrices: %0d",completed);',
  'fd=$fopen("activity_counts.tsv","w");',
  '$fwrite(fd,"offered_starts\\t%0d\\ncompleted_matrices\\t%0d\\n",offered_starts,completed);',
  '$fclose(fd);$finish;end','endmodule']
 (activity/'gate_tb.v').write_text('\n'.join(lines)+'\n');return warmup*period

def finish_row(row,s):
 row.update(fpga_timing_scope='Complete systolic matmul controller and mesh plus benchmark input/output registers; all wrapper resources included',
  fpga_operation='Non-fused approximate square matrix multiplication; output-stationary accumulation',
  fpga_tile_rows=s['size'],fpga_tile_cols=s['size'],fpga_scalar_rows=s['n'],fpga_scalar_cols=s['n'],
  fpga_native_frame_cycles=s['frame_cycles'],fpga_benchmark_frame_cycles=s['frame_cycles']+2,
  fpga_multiplier_pipeline_stages=4 if s['pipelined'] else 0,pipeline_stages='',
  fpga_dynamic_energy_pj_per_product='',fpga_dynamic_energy_pj_per_mac_update='')
 if row['fpga_status']=='passed':
  work=Path(row['fpga_work_dir']);counts=dict(line.split('\t') for line in (work/'activity/activity_counts.tsv').read_text().splitlines())
  p=json.loads((work/'power_metrics.json').read_text());unit=p['timescale'].split()
  duration=p['duration_ticks']*int(unit[0])*{'s':1e9,'ms':1e6,'us':1e3,'ns':1,'ps':1e-3,'fs':1e-6}[unit[1]]
  completed=int(counts['completed_matrices']);updates=completed*s['n']**3
  if completed<=0 or duration<=0:raise ValueError('No completed matrix work in SAIF interval')
  energy=float(row['fpga_dynamic_power_w'])*duration*1000
  row['fpga_functional_vcd_sha256']=digest(s['vcd']) if s.get('vcd') else ''
  row['fpga_routed_vcd_sha256']=digest(work/'activity/routed.vcd')
  row['fpga_saif_sha256']=digest(work/'activity/routed.saif')
  (work/'activity_provenance.json').write_text(json.dumps(dict(functional_vcd_sha256=row['fpga_functional_vcd_sha256'],routed_vcd_sha256=row['fpga_routed_vcd_sha256'],saif_sha256=row['fpga_saif_sha256'],duration_ns=duration,completed_matrices=completed,completed_useful_mac_updates=updates),indent=2)+'\n')
  row.update(fpga_completed_matrices=completed,fpga_completed_useful_mac_updates=updates,
   fpga_offered_start_cycles=int(counts['offered_starts']),fpga_activity_duration_ns=duration,
   fpga_measured_matrices_per_second=completed*1e9/duration,fpga_measured_mac_updates_per_second=updates*1e9/duration,
   fpga_dynamic_energy_pj_per_matrix=energy/completed,fpga_dynamic_energy_pj_per_mac_update=energy/updates,
   fpga_dynamic_energy_pj_per_product=energy/updates,
   fpga_frame_latency_ns=(s['frame_cycles']+2)*float(row['fpga_period_ns']),
   fpga_energy_denominator='Actual completed matrices times N^3; includes fill/drain, reset and idle overhead in measured SAIF interval',
   fpga_routed_matrix_check='All completed matrices and overflow bits match functional VCD',
   fpga_activity_replay_policy='Every source clocked input snapshot; routed max-SDF replay checked against completed source matrices')
