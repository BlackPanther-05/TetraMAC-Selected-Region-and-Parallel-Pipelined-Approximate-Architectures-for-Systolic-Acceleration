"""MAC adapters for the established multiplier FPGA implementation engine."""
import importlib.util,json,math,re,sys
from pathlib import Path
from run_mac_testbenches import ROOT,ACC,DESIGNS,FORMATS
MULTIPLIER=ACC.parent/'Multiplier'
sys.path.insert(0,str(MULTIPLIER))
from fpga_activity import header,changes,expand
spec_module=importlib.util.spec_from_file_location('_multiplier_fpga_engine',MULTIPLIER/'run_fpga_synthesis.py')
engine=importlib.util.module_from_spec(spec_module);spec_module.loader.exec_module(engine)
FPGA=ROOT/'FPGA'
INPUTS=['rst','in_valid','clear','last','A','B','partial_sum']
OUTPUTS=['sum','out_valid','done','overflow','A_forward','B_forward','forward_valid','in_ready']

def initialize():
    """Route shared engine outputs into MAC-only directories."""
    engine.FPGA=FPGA
    engine.wrapper=wrapper
    engine.extract_inputs=extract_cycles
    engine.gate_bench=gate_bench

def specialize(text,quad,piped):
    enabled={'MAC_QUAD':quad,'MAC_PIPE':piped};stack=[];active=True;out=[]
    for line in text.splitlines():
        m=re.match(r'\s*`(ifdef|ifndef)\s+(MAC_QUAD|MAC_PIPE)\s*$',line)
        if m:
            flag=enabled[m[2]];flag=not flag if m[1]=='ifndef' else flag
            stack.append((active,flag));active=active and flag
        elif line.strip()=='`else':
            parent,flag=stack[-1];active=parent and not flag
        elif line.strip()=='`endif':active=stack.pop()[0]
        elif active:out.append(line)
    if stack:raise ValueError('Unbalanced MAC conditional compilation')
    return '\n'.join(out)+'\n'

def make_spec(design,fmt,local):
    folder,lanes,piped=DESIGNS[design];width=32 if fmt==4 else 8
    aw=32 if fmt>=3 else 24
    job=f'{design}_{FORMATS[fmt]}_'+('local' if local else 'external')
    prepared=FPGA/'generated'/job;prepared.mkdir(parents=True,exist_ok=True)
    top=prepared/'accelerator_mac.v';top.write_text(specialize((ROOT/'RTL/accelerator_mac.v').read_text(),lanes==4,piped))
    sources=sorted((ACC/folder).glob('*.v'))+[p for p in sorted((ROOT/'RTL').glob('*.v')) if p.name!='accelerator_mac.v']+[top]
    widths={'rst':1,'in_valid':lanes,'clear':lanes,'last':lanes,'A':lanes*width,'B':lanes*width,'partial_sum':lanes*aw,
      'sum':lanes*aw,'out_valid':lanes,'done':lanes,'overflow':lanes,'A_forward':lanes*width,'B_forward':lanes*width,'forward_valid':lanes,'in_ready':lanes}
    return dict(job=job,design=design,format=FORMATS[fmt],format_id=fmt,width=width,aw=aw,local=local,
       lanes=lanes,quad=lanes==4,pipelined=piped,products_per_cycle=lanes,
       sources=sources,vcd=ROOT/'build'/job/'activity.vcd',ports=INPUTS,outputs=OUTPUTS,widths=widths)

def wrapper(s):
    """Registered OOC characterization shell; overhead belongs to reported PPA."""
    widths=s['widths'];ports=s['ports'];outs=s['outputs']
    lines=['module fpga_top(input clk,',',\n'.join([f'input [{widths[p]-1}:0] {p}' for p in ports]+[f'output reg [{widths[p]-1}:0] {p}' for p in outs]),');']
    lines += [f'reg [{widths[p]-1}:0] {p}_q;' for p in ports]
    lines += [f'wire [{widths[p]-1}:0] {p}_native;' for p in outs]
    lines += [f'accelerator_mac #(.FORMAT({s["format_id"]}),.WIDTH({s["width"]}),.LANES({s["lanes"]}),.AW({s["aw"]}),.LOCAL_ACCUM({s["local"]})) mac(',
              '.clk(clk),'+','.join(f'.{p}({p}_q)' for p in ports)+','+','.join(f'.{p}({p}_native)' for p in outs)+',.product_debug(),.product_valid_debug());',
              'always @(posedge clk) begin']
    lines += [f' {p}_q <= {p};' for p in ports]
    lines += [f' {p} <= {p}_native;' for p in outs]
    lines += ['end','endmodule']
    return '\n'.join(lines)+'\n'

def extract_cycles(vcd,ports,output,limit=65536):
    """Sample every rising input-clock edge; retain identical states/bubbles.

    Unlike combinational changed-state replay, this preserves temporal MAC
    controls and independent lane schedules. Snapshot only stable DUT inputs.
    """
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with Path(vcd).open() as stream,output.open('w') as target:
        signals,scale=header(stream)
        roots={s.path[:-1] for s in signals if s.path[-1]=='clk'}
        roots=[r for r in roots if set(ports+['clk'])<={s.path[-1] for s in signals if s.path[:-1]==r}]
        preferred=[r for r in roots if r[-1]=='dut'];roots=preferred or roots
        if not roots:raise ValueError('Cannot identify MAC DUT input scope in VCD')
        root=min(roots,key=lambda r:(len(r),r));chosen={s.path[-1]:s for s in signals if s.path[:-1]==root and s.path[-1] in ports+['clk']}
        widths={p:chosen[p].width for p in ports};values={};previous='x';count=0;clock_time=None;last_edge=None;periods=set()
        def emit(timestamp):
            nonlocal previous,count,last_edge
            clock=values.get(chosen['clk'].code,'x')
            if previous=='0' and clock=='1':
                if last_edge is not None:periods.add(timestamp-last_edge)
                last_edge=timestamp
                bits=''
                for p in ports:
                    value=expand(values.get(chosen[p].code,'x'),widths[p])
                    if 'x' in value or 'z' in value:raise ValueError(f'Unknown MAC input {p} at clock edge {timestamp}')
                    bits+=value
                target.write(f'{int(bits,2):0{math.ceil(len(bits)/4)}x}\n');count+=1
            previous=clock
        for timestamp,code,value in changes(stream):
            if clock_time is not None and timestamp!=clock_time:
                emit(clock_time)
                if count>=limit:break
            clock_time=timestamp
            if code is not None:values[code]=value
        else:
            if clock_time is not None and count<limit:emit(clock_time)
    if count<2:raise ValueError('Insufficient clocked VCD stimulus')
    result=dict(vectors=count,source_scope='/'.join(root),widths=widths,
       source_vcd=str(Path(vcd).resolve()),replay_policy='Every rising-edge input snapshot; identical states, bubbles and controls retained',
       input_bits=sum(widths.values()),source_timescale=scale,observed_period_ticks=sorted(periods))
    output.with_suffix('.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

def gate_bench(s,period,metadata,activity):
    widths=s['widths'];ports=s['ports'];outs=s['outputs'];lanes=s['lanes'];n=metadata['vectors']
    if metadata['widths']!={p:widths[p] for p in ports}:raise ValueError('VCD input widths do not match selected MAC')
    warmup=math.ceil(100/period)+12
    drain=16 if s['pipelined'] else 8
    bits=sum(widths[p] for p in ports)
    lines=['`timescale 1ns/1ps','module gate_tb;',f'localparam real PERIOD={period:.6f};',
      'reg clk=0;always #(PERIOD/2.0) clk=~clk;']
    lines += [f'reg [{widths[p]-1}:0] {p}={1 if p=="rst" else 0};' for p in ports]
    lines += [f'wire [{widths[p]-1}:0] {p};' for p in outs]
    lines += ['fpga_top dut('+','.join('.'+p+'('+p+')' for p in ['clk']+ports+outs)+');',
      f'reg [{bits-1}:0] vectors[0:{n-1}];integer i,j,fd;integer completed=0;integer accepted=0;',
      f'always @(posedge clk) if($realtime>={warmup*period:.6f}) begin',
      f' for(j=0;j<{lanes};j=j+1) begin',
      "  if(!rst && in_valid[j]===1'b1) accepted=accepted+1;",
      "  if(out_valid[j]===1'b1) completed=completed+1;",' end','end',
      'initial begin',f'$readmemh("inputs.hex",vectors);repeat({warmup}) @(negedge clk);',
      f'for(i=0;i<{n};i=i+1) begin', ' {'+','.join(ports)+'}=vectors[i];@(negedge clk);end',
      "rst=0;in_valid=0;clear=0;last=0;",f'repeat({drain}) @(negedge clk);',
      'fd=$fopen("activity_counts.tsv","w");$fwrite(fd,"accepted\\t%0d\\ncompleted\\t%0d\\n",accepted,completed);$fclose(fd);$finish;',
      'end','endmodule']
    (activity/'gate_tb.v').write_text('\n'.join(lines)+'\n')
    return warmup*period
