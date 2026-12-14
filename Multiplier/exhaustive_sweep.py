"""Chunked exhaustive RTL enumeration; no random stimulus or sampled pairs.

Uses raw bit-pattern CSVs and decodes references in Python. An incomplete or
range-limited sweep is always marked partial. FP32 special values are counted
separately from finite-reference error statistics.
"""
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor


def decode(value, fmt, output=False):
    if fmt == 'Floating_point':
        return struct.unpack('!f', struct.pack('!I', value))[0]
    if fmt == 'FP8_E4M3':
        sign = -1 if value & 128 else 1
        exponent, mantissa = (value >> 3) & 15, value & 7
        if exponent == 15 and mantissa == 7:
            return math.nan
        return sign*(mantissa/8*2**-6 if exponent == 0 else (1+mantissa/8)*2**(exponent-7))
    if fmt in ('Signed_int', 'Fixed_point'):
        bits = 16 if output else 8
        value = value-(1 << bits) if value & (1 << (bits-1)) else value
        return value/(256 if output else 16) if fmt == 'Fixed_point' else value
    return value


def chunk_worker(task):
    binary, folder, fmt, width, start, stop, domain, timeout, start_b, stop_b = task
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder/'raw.csv'
    started = time.perf_counter()
    with (folder/'simulation.log').open('w') as log:
        subprocess.run(['vvp', str(binary), f'+start={start}', f'+stop={stop}',
                        f'+domain={domain}', f'+start_b={start_b}', f'+stop_b={stop_b}', f'+output={raw}'], stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=timeout)
    sums = dict(samples=0, finite_samples=0, nonfinite_reference_pairs=0,
                nonfinite_output_pairs=0, unknown_output_pairs=0,
                mismatches=0, relative_samples=0, zero_reference_errors=0,
                absolute_error_sum=0., relative_error_sum=0., max_abs_error=0.)
    scale = 1 << (width-1)
    with raw.open() as stream:
        for offset, row in enumerate(csv.DictReader(stream)):
            a, b = int(row['A']), int(row['B'])
            # Validate exact enumeration, including order, without retaining pairs.
            if (a, b) != (start+offset//(stop_b-start_b), start_b+offset % (stop_b-start_b)):
                raise ValueError(f'Input coverage mismatch in {raw}')
            sums['samples'] += 1
            if any(c in row['R'].lower() for c in 'xz'):
                sums['unknown_output_pairs'] += 1
                continue
            r = int(row['R'], 16)
            if fmt == 'core':
                exact, approx = (1+a/scale)*(1+b/scale), r/scale
            else:
                exact, approx = decode(a, fmt)*decode(b, fmt), decode(r, fmt, True)
            if not math.isfinite(exact):
                sums['nonfinite_reference_pairs'] += 1
                continue
            if not math.isfinite(approx):
                sums['nonfinite_output_pairs'] += 1
                continue
            error = abs(approx-exact)
            sums['finite_samples'] += 1
            sums['mismatches'] += error != 0
            sums['absolute_error_sum'] += error
            sums['max_abs_error'] = max(sums['max_abs_error'], error)
            if exact:
                sums['relative_error_sum'] += error/abs(exact)
                sums['relative_samples'] += 1
            elif error:
                sums['zero_reference_errors'] += 1
    if sums['samples'] != (stop-start)*(stop_b-start_b):
        raise ValueError(f'Incomplete chunk {start}:{stop}: {sums["samples"]} rows')
    result = dict(start=start, stop=stop, domain=domain, start_b=start_b, stop_b=stop_b, format=fmt, width=width,
                  wall_seconds=time.perf_counter()-started, **sums)
    (folder/'completed.json').write_text(json.dumps(result, indent=2))
    return result


def run(selected, args, root, common, workers):
    # Sweep each independent output explicitly. Only the bench connects one
    # result at a time; the RTL interface always retains all four outputs.
    expanded=[]
    for job in selected:
        if job[0].startswith('four-computation'):
            expanded.extend([(job[0]+f'/lane{lane}',*job[1:]) for lane in range(4)])
        else: expanded.append(job)
    selected=expanded
    root = Path(root)
    rows = []
    report_dir = args.analysis_dir/'exhaustive'
    report_dir.mkdir(parents=True, exist_ok=True)
    # Process configurations one at a time; all workers enumerate disjoint A
    # ranges within each configuration. This bounds live processes and memory.
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for job_id, bench, sources, top, cwd, params, plusargs in selected:
            fmt = 'core' if '-core/' in job_id else bench.parent.name
            width = int(next((p.split('=')[1] for p in plusargs if p.startswith('+width=')), 8)) if fmt == 'core' else (32 if fmt == 'Floating_point' else 8)
            if job_id.startswith('four-computation') and '-core/' in job_id:
                width=int(job_id.split('/')[1][1:])
            domain = 1 << (width-1 if fmt == 'core' else width)
            start = args.start_a
            stop = domain if args.stop_a is None else args.stop_a
            if not 0 <= start < stop <= domain:
                raise ValueError(f'{job_id}: require 0 <= start-a < stop-a <= {domain}')
            expected = (stop-start)*domain
            print(f'{job_id}: enumerate {expected:,} pairs; full domain={domain*domain:,}; workers={workers}', flush=True)
            if args.dry_run:
                continue
            build = root/'build/exhaustive'/job_id
            build.mkdir(parents=True, exist_ok=True)
            if fmt == 'core':
                module, mask = 'approx_t', (1 << (int(next((p.split('=')[1] for p in plusargs if p.startswith('+level=')),0))+1))-1
                port = f'.x(A), .y(B), .Conf_Bit_Mask({width-2}\\\'d{mask}), .f(R)'
                operand_bits, output_bits = width-1, 2*width
                parameter = f'#(.WIDTH({width}))'
            else:
                text = bench.read_text()
                module = re.search(r'`define DESIGN_MODULE\s+(\w+)', text).group(1)
                mask_match = re.search(r'`define CONF_MASK\s+(\d+)\s*\x27b([01]+)', text)
                mask = int(mask_match.group(2), 2) if mask_match else 0
                port = f'.A(A), .B(B), .Conf_Bit_Mask({22 if width == 32 else 6}\\\'d{mask}), .R(R)'
                operand_bits, output_bits, parameter = width, (width if fmt in ('Floating_point','FP8_E4M3') else 16), ''
            if job_id.split('/')[0] in ('proposed','proposed-core','four-regions','four-regions-core'):
                port = re.sub(r',\s*\.Conf_Bit_Mask\([^)]*\)', '', port)
            if job_id.startswith('four-computation'):
                lane=int(job_id.rsplit('/lane',1)[1])
                pa,pb,pr=('x','y','f') if fmt=='core' else ('A','B','R')
                connections=[]
                for i in range(4):
                    connections.extend([f'.{pa}{i}('+('A' if i==lane else f"{operand_bits}'d0")+')',
                                        f'.{pb}{i}('+('B' if i==lane else f"{operand_bits}'d0")+')'])
                    if i==lane: connections.append(f'.{pr}{i}(R)')
                port=', '.join(connections)
                if job_id.startswith('four-computation-pipeline'):
                    port += ", .clk(clk), .rst(rst)" + ''.join(f", .in_valid{i}(1'b1), .out_valid{i}()" for i in range(4))
                    if '-power-' in job_id:
                        port += f", .low_power_mode(1'b{int('-power-low' in job_id)})" + ''.join(f', .in_ready{i}()' for i in range(4))
            # Remove Python escaping used above to preserve the Verilog apostrophe.
            port = port.replace(chr(92), '')
            template = f'''`timescale 1ns/1ps
module exhaustive_tb;
reg [{operand_bits-1}:0] A,B;
wire [{output_bits-1}:0] R;
reg [63:0] ai,bi,start_a,stop_a,domain,start_b,stop_b;
string output_path;
integer fd;
{module} {parameter} dut({port});
initial begin
 if (!$value$plusargs("start=%d",start_a) || !$value$plusargs("stop=%d",stop_a)
 || !$value$plusargs("start_b=%d",start_b) || !$value$plusargs("stop_b=%d",stop_b)
 || !$value$plusargs("domain=%d",domain) || !$value$plusargs("output=%s",output_path))
   $fatal(1,"Missing range/output arguments");
 fd=$fopen(output_path,"w");
 if (!fd) $fatal(1,"Cannot open raw CSV");
 $fdisplay(fd,"A,B,R");
 for(ai=start_a;ai<stop_a;ai=ai+1) begin
  for(bi=start_b;bi<stop_b;bi=bi+1) begin
   A=ai; B=bi; #1;
   $fdisplay(fd,"%0d,%0d,%h",ai,bi,R);
  end
 end
 $fclose(fd); $finish;
end
endmodule
'''
            if job_id.startswith('four-computation-pipeline'):
                template=template.replace('module exhaustive_tb;', 'module exhaustive_tb;\nreg clk=0;always #5 clk=~clk;reg rst=1;')
                template=template.replace('initial begin\n', 'initial begin\n repeat(2) @(negedge clk);rst=0;\n',1)
                template=template.replace('A=ai; B=bi; #1;', '@(negedge clk); A=ai; B=bi; repeat(4) @(posedge clk); #1;')
                if '-power-low' in job_id:
                    template=template.replace('repeat(4) @(posedge clk); #1;', 'repeat(8) @(posedge clk); #1;')
            fingerprint = hashlib.sha256(template.encode())
            for source in sources:
                fingerprint.update(source.read_bytes())
            stamp = build/'source_sha256.txt'
            if args.resume and stamp.exists() and stamp.read_text() != fingerprint.hexdigest():
                raise ValueError(f'RTL changed since checkpoints: {build}; use a fresh build folder or rerun without --resume')
            # Every checkpoint is tied to this fingerprint in addition to ranges.
            fingerprint_hex = fingerprint.hexdigest()
            generated = build/'exhaustive_tb.v'
            generated.write_text(template)
            binary = build/'simulation.vvp'
            with (build/'compile.log').open('w') as log:
                subprocess.run(['iverilog','-g2012','-s','exhaustive_tb','-o',str(binary),*map(str,sources),str(generated)], stdout=log, stderr=subprocess.STDOUT, check=True, timeout=args.timeout)
            if args.compile_only:
                continue
            stamp.write_text(fingerprint_hex)
            def tasks():
                for a in range(start, stop, args.chunk_a):
                    b = min(a+args.chunk_a, stop)
                    for start_b in range(0, domain, args.chunk_b):
                        stop_b = min(start_b+args.chunk_b, domain)
                        folder = build/f'chunk_{a}_{b}_b{start_b}_{stop_b}'
                        yield (binary, folder, fmt, width, a, b, domain, args.timeout, start_b, stop_b)
            # Bounded batches avoid queuing millions of chunks for FP32.
            iterator = iter(tasks())
            totals = None
            covered = start
            while True:
                batch = []
                for _ in range(workers):
                    task = next(iterator, None)
                    if task is None:
                        break
                    marker = task[1]/'completed.json'
                    if args.resume and marker.exists():
                        cached = json.loads(marker.read_text())
                        if (cached['start'],cached['stop'],cached['domain'],cached['start_b'],cached['stop_b'],cached.get('source_sha256')) != (task[4],task[5],domain,task[8],task[9],fingerprint_hex):
                            raise ValueError(f'Invalid checkpoint: {marker}')
                        batch.append(cached)
                    else:
                        batch.append((pool.submit(chunk_worker, task), task))
                if not batch:
                    break
                for item in batch:
                    if not isinstance(item, dict):
                        future, task = item
                        item = future.result()
                        item['source_sha256'] = fingerprint_hex
                        (task[1]/'completed.json').write_text(json.dumps(item,indent=2))
                    if totals is None:
                        totals = {k:0 for k in item if k not in ('start','stop','domain','format','width','start_b','stop_b','source_sha256')}
                    for key in totals:
                        totals[key] = max(totals[key],item[key]) if key=='max_abs_error' else totals[key]+item[key]
                    covered = item['stop']
                finite = totals['finite_samples']
                result = dict(job=job_id, format=fmt, width=width, tested_pairs=totals['samples'],
                              expected_domain_pairs=domain*domain, coverage_pct=100*totals['samples']/(domain*domain),
                              coverage_status='exhaustive' if start==0 and totals['samples']==domain*domain else 'partial',
                              completed_a_stop=covered, requested_a_stop=stop, workers=workers,
                              mape_pct=100*totals['relative_error_sum']/totals['relative_samples'] if totals['relative_samples'] else '',
                              mismatch_pct=100*totals['mismatches']/finite if finite else '', **totals)
                (build/'progress.json').write_text(json.dumps(result,indent=2))
                print(f'  {totals["samples"]:,}/{expected:,} tested pairs ({result["coverage_status"]})', flush=True)
            rows.append(result)
            path=report_dir/'comparison.csv'
            with path.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
                writer.writeheader(); writer.writerows(rows)
    return 0
