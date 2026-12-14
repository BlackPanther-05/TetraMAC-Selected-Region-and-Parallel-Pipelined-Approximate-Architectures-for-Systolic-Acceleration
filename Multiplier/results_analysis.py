"""Streaming CSV/VCD analysis. No synthesis timing is inferred from RTL delays."""
import csv
import hashlib
import math
from pathlib import Path
import re


def error_metrics(path):
    n = mismatches = invalid = relative_n = zero_errors = 0
    recorded = nonfinite_reference = nonfinite_output = 0
    absolute = relative = maximum = 0.0
    signature = hashlib.sha256()
    with Path(path).open() as stream:
        reader = csv.reader(stream)
        first = next(reader, None)
        if first is None:
            raise ValueError('Empty CSV')
        binary = 'f_exact_bin' in first
        header = binary or any('Acc_Result' in v for v in first)
        def rows():
            if not header:
                yield first
            yield from reader
        for row in rows():
            if not row:
                continue
            recorded += 1
            try:
                if binary:
                    exact, approx = int(row[4], 2), int(row[3], 2)
                    inputs = (int(row[1], 2), int(row[2], 2))
                else:
                    exact, approx = float(row[3]), float(row[4])
                    inputs = (float(row[1]), float(row[2]))
                signature.update(repr(tuple(row[7:9]) if len(row) >= 10 else inputs).encode() + b'\n')
                if not math.isfinite(exact):
                    nonfinite_reference += 1
                    continue
                if not math.isfinite(approx):
                    nonfinite_output += 1
                    continue
                if not all(math.isfinite(v) for v in inputs):
                    raise ValueError('nonfinite input with finite reference')
            except (ValueError, IndexError, OverflowError):
                invalid += 1
                continue
            n += 1
            error = abs(approx-exact)
            absolute += error
            mismatches += error != 0
            maximum = max(maximum, error)
            if exact != 0:
                relative += error/abs(exact)
                relative_n += 1
            elif error:
                zero_errors += 1
    if not n:
        raise ValueError(f'No numeric rows in {path}')
    return dict(samples=n, recorded_samples=recorded, nonfinite_reference_rows=nonfinite_reference,
                nonfinite_output_rows=nonfinite_output, invalid_rows=invalid,
                mismatch_pct=100*(mismatches+nonfinite_output)/(n+nonfinite_output),
                mape_pct=100*relative/relative_n if relative_n else '',
                mae=absolute/n, max_abs_error=maximum,
                relative_samples=relative_n, zero_reference_errors=zero_errors,
                stimulus_sha256=signature.hexdigest())


def switching_metrics(path, samples):
    # Deduplicate VCD identifiers, so aliases/ports are counted once. Only
    # DUT scopes are included; golden references and testbench state excluded.
    scopes, signals, previous = [], {}, {}
    toggles = unknown = timestamp = 0
    tick_seconds = None
    with Path(path).open() as stream:
        for line in stream:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == '$scope':
                scopes.append(parts[2])
            elif parts[0] == '$upscope':
                scopes.pop()
            elif parts[0] == '$timescale':
                declaration = line
                while '$end' not in declaration:
                    declaration += next(stream)
                match = re.search(r'(\d+)\s*(s|ms|us|ns|ps|fs)\b', declaration)
                if match:
                    tick_seconds = int(match[1])*dict(s=1, ms=1e-3, us=1e-6, ns=1e-9, ps=1e-12, fs=1e-15)[match[2]]
            elif parts[0] == '$var':
                if any(s.lower() in ('dut', 'm1', 'revised_dut', 'm_approx_t') for s in scopes[1:]) and parts[1] in ('wire', 'reg', 'logic'):
                    signals[parts[3]] = int(parts[2])
            elif parts[0] == '$enddefinitions':
                break
        if not signals:
            raise ValueError(f'No DUT logic signals found in {path}')
        for line in stream:
            line = line.strip()
            if not line:
                continue
            if line[0] == '#':
                timestamp = int(line[1:])
                continue
            if line[0] in 'bB':
                value, code = line[1:].split()
            elif line[0] in '01xXzZ':
                value, code = line[0], line[1:]
            else:
                continue
            if code not in signals:
                continue
            width = signals[code]
            value = value.lower().rjust(width, value[0] if value[0] in 'xz' else '0')[-width:]
            old = previous.get(code)
            if old is not None and not any(c in old or c in value for c in 'xz'):
                toggles += (int(old, 2) ^ int(value, 2)).bit_count()
            elif old is not None:
                for a, b in zip(old, value):
                    if a in '01' and b in '01':
                        toggles += a != b
                    elif a != b:
                        unknown += 1
            previous[code] = value
    bits = sum(signals.values())
    duration = timestamp*tick_seconds if tick_seconds is not None else None
    return dict(dut_bits=bits, dut_bit_toggles=toggles, unknown_bit_changes=unknown,
                switching_factor=toggles/(bits*samples),
                simulated_seconds=duration if duration is not None else '',
                dut_toggle_rate_hz=toggles/duration if duration else '')


def write_report(rows, folder, filename="comparison.csv"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for row in rows for k in row))
    path = folder/filename
    if filename == 'comparison.csv':
        from comparison_store import update_comparison
        update_comparison(path, rows, kind='simulation')
    else:
        with path.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print('\nRESULTS COMPARISON (NA = unavailable)')
    print(f'{"Design / format / test":76} {"Status":12} {"CSV MAPE %":>12} {"Fmt MAPE %":>12} {"Fmt mismatch %":>14} {"Switch factor":>13} {"Sim vectors/s":>14}')
    for row in rows:
        def num(key):
            value = row.get(key)
            return f'{value:.6g}' if isinstance(value, (int, float)) else 'NA'
        print(f'{row["job"]:76} {row["status"]:12} {num("mape_pct"):>12} {num("rounded_mape_pct"):>12} {num("rounded_mismatch_pct"):>14} {num("switching_factor"):>13} {num("simulation_vectors_per_second"):>14}')
    print(f'\nCSV: {path}')
    print('Fmt metrics use the rounded output-format reference; CSV MAPE retains the original reference.')
    print('Speed above is simulator throughput, not hardware speed. RTL VCD activity is stimulus-dependent.')
    return path
