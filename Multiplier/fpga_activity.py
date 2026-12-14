"""Streaming VCD stimulus extraction and bit-accurate VCD-to-SAIF conversion.

No default toggle percentages are substituted for missing simulation activity.
"""
from dataclasses import dataclass
from pathlib import Path
import json
import re


@dataclass(frozen=True)
class Signal:
    path: tuple
    code: str
    width: int
    low: int = 0
    ascending: bool = False


def header(stream):
    scopes=[];signals=[];timescale=None
    for line in stream:
        words=line.split()
        if not words:continue
        if words[0]=='$scope':scopes.append(words[2].lstrip('\\'))
        elif words[0]=='$upscope':scopes.pop()
        elif words[0]=='$timescale':
            declaration=line
            while '$end' not in declaration:declaration+=next(stream)
            match=re.search(r'(\d+)\s*(s|ms|us|ns|ps|fs)',declaration)
            if not match:raise ValueError('Invalid VCD timescale')
            timescale=(int(match[1]),match[2])
        elif words[0]=='$var' and words[1] in ('wire','reg','logic','integer'):
            width=int(words[2]);ref=words[4].lstrip('\\')
            bounds=re.search(r'\[(-?\d+):(-?\d+)\]', ' '.join(words[5:]))
            signals.append(Signal(tuple(scopes)+(ref,),words[3],width,min(int(bounds[1]),int(bounds[2])) if bounds else 0,
                                  bool(bounds and int(bounds[1])<int(bounds[2]))))
        elif words[0]=='$enddefinitions':break
    if timescale is None:raise ValueError('VCD has no timescale')
    if not signals:raise ValueError('VCD has no digital signals')
    return signals,timescale


def changes(stream):
    time=0
    for line in stream:
        line=line.strip()
        if not line:continue
        if line[0]=='#':
            time=int(line[1:]);yield time,None,None
        elif line[0] in 'bB':
            value,code=line[1:].split();yield time,code,value.lower()
        elif line[0] in '01xXzZ':yield time,line[1:],line[0].lower()


def expand(value,width):
    return value.rjust(width,value[0] if value[0] in 'xz' else '0')[-width:]


def extract_inputs(vcd, ports, output, limit=65536):
    """Record changed DUT input states, then replay one state per clock cycle."""
    with Path(vcd).open() as stream:
        signals,scale=header(stream)
        candidates={s.path[:-1] for s in signals if s.path[-1] in ports}
        candidates=[p for p in candidates if set(ports)<={s.path[-1] for s in signals if s.path[:-1]==p}]
        preferred=[p for p in candidates if p[-1].lower() in ('dut','m1','revised_dut','m_approx_t')]
        candidates=preferred or candidates
        if not candidates:raise ValueError(f'Cannot find all DUT inputs {ports} in {vcd}')
        root=min(candidates,key=lambda p:(len(p),p))
        chosen={s.path[-1]:s for s in signals if s.path[:-1]==root and s.path[-1] in ports}
        ids={s.code for s in chosen.values()};values={};last_time=None;dirty=False;last_word=None
        count=0;raw_bits=sum(chosen[p].width for p in ports)
        output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
        with output.open('w') as target:
            def emit():
                nonlocal count,last_word
                if not all(chosen[p].code in values for p in ports):return
                bits=''.join(expand(values[chosen[p].code],chosen[p].width) for p in ports)
                if 'x' in bits or 'z' in bits:return
                word=int(bits,2)
                if word==last_word:return
                target.write(f'{word:0{(raw_bits+3)//4}x}\n');last_word=word;count+=1
            for time,code,value in changes(stream):
                if last_time is not None and time!=last_time and dirty:
                    emit();dirty=False
                    if count>=limit:break
                last_time=time
                if code in ids:values[code]=value;dirty=True
            if dirty and count<limit:emit()
    if count<2:raise ValueError(f'Fewer than two known input states in {vcd}')
    metadata=dict(source_vcd=str(Path(vcd).resolve()),source_scope='/'.join(root),vectors=count,
                  input_bits=raw_bits,ports=ports,vcd_timescale=f'{scale[0]} {scale[1]}',
                  replay_policy='Changed known input states; one state per target clock cycle',
                  stimulus_limit=limit)
    output.with_suffix('.json').write_text(json.dumps(metadata,indent=2))
    return metadata


def saif_name(name):
    return re.sub(r'([\\\s()\[\]])',r'\\\1',name)


def vcd_to_saif(vcd, output, scope='gate_tb/dut', warmup_ticks=0, warmup_ns=None, allowed_nets=None):
    """Accumulate T0/T1/TX and known transitions per bit, including SDF glitches.

    Exclude the reset/startup interval and normalize the selected DUT root to
    fpga_top. Aliases receive identical statistics without double counting time.
    """
    scope=tuple(scope.strip('/').split('/'));states={};duration=0;selected=[]
    if isinstance(allowed_nets,(str,Path)):
        allowed_nets=set(Path(allowed_nets).read_text().splitlines())
    with Path(vcd).open() as stream:
        signals,timescale=header(stream)
        if warmup_ns is not None:
            units={'s':1.,'ms':1e-3,'us':1e-6,'ns':1e-9,'ps':1e-12,'fs':1e-15}
            warmup_ticks=int(round(warmup_ns*1e-9/(timescale[0]*units[timescale[1]])))
        selected=[s for s in signals if s.path[:len(scope)]==scope]
        if not selected:raise ValueError(f'No VCD signals below {"/".join(scope)}')
        widths={s.code:s.width for s in selected}
        # state = old bit-vector, timestamp of last change, per-bit [T0,T1,TX,TC].
        for code,width in widths.items():states[code]=['x'*width,0,[[0,0,0,0] for _ in range(width)]]
        for time,code,value in changes(stream):
            duration=max(duration,time)
            if code not in states:continue
            old,last,stats=states[code]
            elapsed=max(0,time-max(last,warmup_ticks))
            new=expand(value,widths[code])
            for i,(a,b) in enumerate(zip(old,new)):
                stats[i][0 if a=='0' else 1 if a=='1' else 2]+=elapsed
                if time>warmup_ticks and a in '01' and b in '01' and a!=b:stats[i][3]+=1
            states[code]=[new,time,stats]
    if duration<=warmup_ticks:raise ValueError('VCD has no measured interval after warmup')
    for old,last,stats in states.values():
        elapsed=duration-max(last,warmup_ticks)
        for bit,record in zip(old,stats):record[0 if bit=='0' else 1 if bit=='1' else 2]+=elapsed
    duration-=warmup_ticks
    tree={'nets':{},'children':{}};unknown=total=transitions=0
    for signal in selected:
        relative=signal.path[len(scope):]
        if not relative:continue
        node=tree
        for part in relative[:-1]:node=node['children'].setdefault(part,{'nets':{},'children':{}})
        stats=states[signal.code][2]
        for i,record in enumerate(stats):
            bit_index=signal.low+i if signal.ascending else signal.low+signal.width-1-i
            name=relative[-1]+(f'[{bit_index}]' if signal.width>1 else '')
            full_name='/'.join(relative[:-1]+(name,))
            if allowed_nets is not None and full_name not in allowed_nets:
                continue
            node['nets'][name]=record
            unknown+=record[2];total+=duration;transitions+=record[3]
    if not total:raise ValueError('No physical net bits matched the VCD')
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('w') as target:
        target.write('(SAIFILE\n (SAIFVERSION "2.0")\n (DIRECTION "backward")\n (DESIGN "fpga_top")\n (VENDOR "VCD converter")\n (PROGRAM_NAME "fpga_activity.py")\n (VERSION "1.0")\n (DIVIDER /)\n')
        target.write(f' (TIMESCALE {timescale[0]} {timescale[1]})\n (DURATION {duration})\n')
        def write_node(name,node,indent):
            target.write(' '*indent+f'(INSTANCE {saif_name(name)}\n')
            if node['nets']:
                target.write(' '*(indent+1)+'(NET\n')
                for net,(t0,t1,tx,tc) in sorted(node['nets'].items()):
                    target.write(' '*(indent+2)+f'({saif_name(net)} (T0 {t0}) (T1 {t1}) (TX {tx}) (TC {tc}) (IG 0))\n')
                target.write(' '*(indent+1)+')\n')
            def nonempty(body):
                return bool(body['nets']) or any(nonempty(c) for c in body['children'].values())
            for child,body in sorted(node['children'].items()):
                if nonempty(body):write_node(child,body,indent+1)
            target.write(' '*indent+')\n')
        write_node('fpga_top',tree,1);target.write(')\n')
    result=dict(saif_file=str(output.resolve()),duration_ticks=duration,timescale=f'{timescale[0]} {timescale[1]}',
                signal_aliases=len(selected),physical_net_bits=total//duration,known_transitions=transitions,
                unknown_time_pct=100*unknown/total if total else 100,source_vcd=str(Path(vcd).resolve()))
    output.with_suffix('.json').write_text(json.dumps(result,indent=2))
    return result
