#!/usr/bin/env python3
"""Compare single-TEP and four-region signed-error beams versus TEP distance.

Only reads existing simulation CSVs; never compiles or simulates RTL.
Dependencies: numpy and matplotlib.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import os
from pathlib import Path
import tempfile

os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir()) / 'approx_multiplier_matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
REGIONS = ((1.25, 1.25), (1.25, 1.75), (1.75, 1.25), (1.75, 1.75))


def load_regions(path, width, distance, design="four-regions"):
    centers = REGIONS if design != "single-tep" else ((1.5, 1.5),)
    scale = 1 << (width-1)
    groups = [[] for _ in centers]
    with path.open() as stream:
        reader = csv.DictReader(stream)
        required = {'x_bin', 'y_bin', 'f_approx_bin'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'{path} must be a normalized-core CSV with {sorted(required)}')
        for line, row in enumerate(reader, 2):
            try:
                if len(row['x_bin']) != width-1 or len(row['y_bin']) != width-1:
                    raise ValueError('operand bit width does not match --widths')
                x, y, f = (int(row[name], 2) for name in ('x_bin', 'y_bin', 'f_approx_bin'))
                if not (0 <= x < scale and 0 <= y < scale):
                    raise ValueError('operand out of range')
            except (ValueError, TypeError) as exc:
                raise ValueError(f'{path}:{line}: {exc}') from exc
            index = 2*int(x >= scale//2) + int(y >= scale//2) if design != "single-tep" else 0
            if design.startswith('four-computation'):
                # Compare each fixed lane only over its own region to keep
                # the same domain as the selected-region architecture.
                if int(row['Lane'])!=index:
                    continue
            cx, cy = centers[index]
            X, Y = 1+x/scale, 1+y/scale
            dx, dy = abs(X-cx), abs(Y-cy)
            d = {'euclidean': lambda: np.hypot(dx, dy), 'x': lambda: dx, 'y': lambda: dy}[distance]()
            # Exact integer product avoids the floor in the CSV's f_exact_bin.
            # f/S is the normalized approximate product; true exact is X*Y.
            product = (scale+x)*(scale+y)
            error_pct = 100*(f*scale-product)/product
            groups[index].append((X, Y, dx, dy, d, error_pct))
    return [np.asarray(group, dtype=float).reshape(-1, 6) for group in groups]


def bin_distribution(data, count, max_distance):
    edges = np.linspace(0, max_distance, count+1)
    indices = np.minimum(np.searchsorted(edges, data[:, 4], side='right')-1, count-1)
    rows = []
    for i in range(count):
        values = data[indices == i, 5]
        row = dict(distance_low=edges[i], distance_high=edges[i+1],
                   distance_mid=(edges[i]+edges[i+1])/2, samples=len(values))
        for key, value in zip(('mean_error_pct', 'median_error_pct', 'p05_error_pct', 'p95_error_pct', 'min_error_pct', 'max_error_pct'),
                              (np.mean(values), np.median(values), np.percentile(values, 5), np.percentile(values, 95), np.min(values), np.max(values)) if len(values) else ('',)*6):
            row[key] = value
        rows.append(row)
    return rows


def write_csv(path, rows, fields=None):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot_region(ax, data, bins, index, width, max_distance, max_points, distance,
                design="four-regions", beam=None, ylim=None):
    cx, cy = REGIONS[index] if design != "single-tep" else (1.5, 1.5)
    if not len(data):
        ax.set_title(f'Region {index}: no samples')
        return
    rng = np.random.default_rng(0)
    sample = data if max_points == 0 or len(data) <= max_points else data[rng.choice(len(data), max_points, replace=False)]
    ax.scatter(sample[:, 4], sample[:, 5], s=5, alpha=.16, color='#3465a4',
               linewidths=0, rasterized=True, label='Input pairs')
    valid = [b for b in bins if b['samples']]
    centers = [b['distance_mid'] for b in valid]
    ax.fill_between(centers, [b['p05_error_pct'] for b in valid], [b['p95_error_pct'] for b in valid],
                    color='#e69f00', alpha=.25, label='5th–95th percentile per bin')
    ax.plot(centers, [b['mean_error_pct'] for b in valid], color='#b34b00', linewidth=1.6, label='Mean signed error per bin')
    ax.axhline(0, color='black', linewidth=.8, linestyle='--')
    label = {'euclidean': 'Absolute distance to TEP: √((X−cx)² + (Y−cy)²)',
             'x': 'Absolute X distance to TEP: |X−cx|', 'y': 'Absolute Y distance to TEP: |Y−cy|'}[distance]
    ax.set(xlabel=label, ylabel='Signed relative error (%)', xlim=(0, max_distance),
           title=f'Region {index}: TEP ({cx}, {cy}) · WIDTH={width}\n{len(data):,} pairs · MAPE={np.mean(abs(data[:,5])):.5f}%')
    if beam and beam['angle_deg'] != '':
        fit_x = np.array([beam['fit_distance_min'], beam['fit_distance_max']])
        for side, color in (('upper', '#b2182b'), ('lower', '#2166ac')):
            ax.plot(fit_x, beam[f'{side}_slope']*fit_x+beam[f'{side}_intercept'],
                    color=color, linestyle='--', linewidth=1.5, label=f'{side.capitalize()} beam fit')
        ax.text(.03, .97, f"Beam opening: {beam['angle_deg']:.3f}°", transform=ax.transAxes,
                va='top', bbox=dict(facecolor='white', alpha=.85, edgecolor='none'))
    if ylim is not None:
        ax.set_ylim(ylim)
    # Equal data-unit scaling makes the drawn angle equal atan(slope).
    ax.set_aspect('equal', adjustable='box')
    ax.grid(alpha=.2)
    ax.legend(fontsize=8, loc='best')


def fit_beam(bins, min_samples=20):
    """Weighted linear fits to the 5th/95th percentiles, with free intercepts.

    The opening is atan(upper slope)-atan(lower slope), in percentage-error
    units per normalized distance unit. It is a fitted distribution descriptor,
    not a confidence interval or a unit-independent physical angle.
    """
    valid = [b for b in bins if b['samples'] >= min_samples]
    result = dict(angle_deg='', upper_slope='', lower_slope='',
                  upper_intercept='', lower_intercept='', upper_rmse_pct='',
                  lower_rmse_pct='', fit_bins=len(valid), fit_samples=sum(b['samples'] for b in valid),
                  fit_distance_min='', fit_distance_max='', fit_status='insufficient_bins')
    if len(valid) < 3:
        return result
    x = np.array([b['distance_mid'] for b in valid])
    weights = np.array([b['samples'] for b in valid], dtype=float)
    matrix = np.column_stack((x, np.ones(len(x))))
    for side, field in (('lower', 'p05_error_pct'), ('upper', 'p95_error_pct')):
        y = np.array([b[field] for b in valid])
        slope, intercept = np.linalg.lstsq(matrix*np.sqrt(weights[:, None]), y*np.sqrt(weights), rcond=None)[0]
        result[f'{side}_slope'] = float(slope)
        result[f'{side}_intercept'] = float(intercept)
        result[f'{side}_rmse_pct'] = float(np.sqrt(np.average((y-(slope*x+intercept))**2, weights=weights)))
    opening = float(np.degrees(np.arctan(result['upper_slope'])-np.arctan(result['lower_slope'])))
    result.update(angle_deg=opening if opening >= 0 else '',
                  fit_distance_min=float(x.min()), fit_distance_max=float(x.max()),
                  fit_status='ok' if opening >= 0 else 'nondiverging_envelope')
    return result


def all_point_beam(data):
    """Smallest origin-anchored angular cone containing every observed pair.

    No binning, percentile rejection, or subsampling contributes to this angle.
    Nonzero error at distance zero is a vertical ray, not silently discarded.
    """
    result = dict(angle_deg='', upper_slope='', lower_slope='',
                  upper_intercept=0., lower_intercept=0., upper_rmse_pct='', lower_rmse_pct='',
                  fit_bins=0, fit_samples=len(data), fit_distance_min=0.,
                  fit_distance_max=float(data[:,4].max()) if len(data) else 0., fit_status='no_samples')
    if not len(data):
        return result
    angles = np.arctan2(data[:,5], data[:,4])
    lower = min(0., float(angles.min()))
    upper = max(0., float(angles.max()))
    result.update(angle_deg=float(np.degrees(upper-lower)),
                  upper_slope=float(np.tan(upper)) if upper < np.pi/2 else float('inf'),
                  lower_slope=float(np.tan(lower)) if lower > -np.pi/2 else -float('inf'),
                  fit_status='all_observed_points_enclosed')
    return result


def coverage(groups, width):
    scale = 1 << (width-1)
    pairs = np.concatenate(groups)[:,:2]
    encoded = np.rint((pairs-1)*scale).astype(np.int64)
    unique = len(np.unique(encoded, axis=0))
    expected = scale*scale
    return dict(unique_pairs=unique, expected_pairs=expected,
                coverage_pct=100*unique/expected,
                coverage_status='exhaustive' if unique == expected else 'partial')


def analyze_width(task):
    width, args = task
    designs = {'single-tep': args.single_input_dir, 'four-regions': args.input_dir}
    if args.include_parallel:
        designs['four-computation']=args.parallel_input_dir
    if getattr(args,'include_pipeline',False):
        designs['four-computation-pipeline']=args.pipeline_input_dir
    if getattr(args,'include_power_modes',False):
        for mode in ('high','low'):
            designs['four-computation-pipeline-power-'+mode]=ROOT/'Simulation_Results/RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes'/mode
    all_angles, comparisons = [], []
    groups_by_design = {design: load_regions(folder/f'results_w{width}_level0.csv', width, args.distance, design)
                        for design, folder in designs.items()}
    coverage_by_design = {design: coverage(groups, width) for design, groups in groups_by_design.items()}
    for design, info in coverage_by_design.items():
        print(f'WIDTH={width} {design}: {info["unique_pairs"]:,}/{info["expected_pairs"]:,} unique pairs; {info["coverage_status"]}', flush=True)
        if width == 24 and info['coverage_status'] != 'exhaustive':
            info['coverage_status'] = 'sampled'
            recorded = sum(len(g) for g in groups_by_design[design])
            if recorded != args.sample_cases and not args.allow_partial:
                raise ValueError(f'{design} WIDTH=24 has {recorded} rows, expected {args.sample_cases}. Rerun its core testbench first.')
        if width == 8 and info['coverage_status'] != 'exhaustive' and not args.allow_partial:
            raise ValueError(f'{design} WIDTH={width} is not exhaustive. Run complete enumeration first; --allow-partial is explicitly exploratory.')
    global_limit = np.sqrt(2)*.5 if args.distance == 'euclidean' else .5
    max_error = max((np.max(np.abs(data[:,5])) for groups in groups_by_design.values() for data in groups if len(data)), default=1)
    ylim = (-max(max_error*1.05, .01), max(max_error*1.05, .01))
    width_folder = args.output_dir/f'w{width}'/args.distance/args.beam_method
    pooled = {}
    for design, groups in groups_by_design.items():
        folder = width_folder/design
        folder.mkdir(parents=True, exist_ok=True)
        extent = .25 if design != 'single-tep' else .5
        max_distance = np.sqrt(2)*extent if args.distance == 'euclidean' else extent
        overview, axes = plt.subplots(2, 2, figsize=(14, 12), sharex=True, sharey=True) if design != 'single-tep' else plt.subplots(figsize=(9, 8))
        axes = np.asarray(axes).reshape(-1)
        summary = []
        for index, data in enumerate(groups):
            bins = bin_distribution(data, args.bins, max_distance)
            beam = all_point_beam(data) if args.beam_method == 'all-points' else fit_beam(bins, args.min_bin_samples)
            row = dict(design=design, width=width, region=index, scope='region', distance=args.distance,
                       samples=len(data), beam_method=args.beam_method, **coverage_by_design[design], **beam)
            all_angles.append(row)
            summary.append(row)
            prefix = folder/f'region_{index}'
            fields = ['X', 'Y', 'abs_distance_x', 'abs_distance_y', 'absolute_distance', 'signed_relative_error_pct']
            write_csv(prefix.with_name(prefix.name+'_points.csv'), [dict(zip(fields, point)) for point in data], fields)
            write_csv(prefix.with_name(prefix.name+'_bins.csv'), bins)
            fig, ax = plt.subplots(figsize=(9, 8))
            plot_region(ax, data, bins, index, width, global_limit, args.max_points, args.distance, design, beam, ylim)
            fig.suptitle(f'{design} — {coverage_by_design[design]["coverage_status"]}')
            fig.tight_layout()
            fig.savefig(prefix.with_suffix('.png'), dpi=180)
            plt.close(fig)
            plot_region(axes[index], data, bins, index, width, global_limit, args.max_points, args.distance, design, beam, ylim)
            angle = f"{beam['angle_deg']:.4f}°" if beam['angle_deg'] != '' else beam['fit_status']
            print(f'WIDTH={width} {design} region={index}: beam angle={angle} ({len(data):,} pairs)')
        overview.suptitle(f'{design}: {coverage_by_design[design]["coverage_status"]} signed-error beams')
        overview.tight_layout(rect=(0, 0, 1, .96))
        overview.savefig(folder/'all_regions.png', dpi=180)
        plt.close(overview)
        write_csv(folder/'summary.csv', summary)
        combined = np.concatenate(groups)
        bins = bin_distribution(combined, args.bins, max_distance)
        pooled[design] = (combined, bins, all_point_beam(combined) if args.beam_method == 'all-points' else fit_beam(bins, args.min_bin_samples))
        all_angles.append(dict(design=design, width=width, region='all', scope='pooled',
                               distance=args.distance, samples=len(combined), beam_method=args.beam_method, **coverage_by_design[design], **pooled[design][2]))
    single, four = pooled['single-tep'][2], pooled['four-regions'][2]
    delta = four['angle_deg']-single['angle_deg'] if single['angle_deg'] != '' and four['angle_deg'] != '' else ''
    comparisons.append(dict(width=width, distance=args.distance, beam_method=args.beam_method,
                            coverage_status='exhaustive' if all(c['coverage_status']=='exhaustive' for c in coverage_by_design.values()) else ('sampled' if width == 24 else 'partial'), single_tep_angle_deg=single['angle_deg'],
                            four_regions_pooled_angle_deg=four['angle_deg'], four_minus_single_deg=delta))
    print(f"WIDTH={width} pooled comparison: single={single['angle_deg']}°, four={four['angle_deg']}°, difference={delta}°")
    if 'four-computation' in pooled:
        parallel=pooled['four-computation'][2]
        print(f"WIDTH={width} four-computation pooled angle={parallel['angle_deg']}° (own-region pairs)")
        comparisons[-1].update(four_computation_pooled_angle_deg=parallel['angle_deg'],
            parallel_minus_single_deg=parallel['angle_deg']-single['angle_deg'] if parallel['angle_deg']!='' and single['angle_deg']!='' else '')
    fig, axes = plt.subplots(1, len(pooled), figsize=(7*len(pooled), 8), sharex=True, sharey=True)
    for ax, (design, (data, bins, beam)) in zip(axes, pooled.items()):
        # Pooled four-region panel uses each point's own selected TEP distance.
        plot_region(ax, data, bins, 0, width, global_limit, args.max_points, args.distance, design, beam, ylim)
        ax.set_title(f'{design}: all {len(data):,} pairs')
    fig.suptitle(f'WIDTH={width}: single-TEP versus four-region error beam')
    fig.tight_layout(rect=(0, 0, 1, .96))
    fig.savefig(width_folder/'design_comparison.png', dpi=180)
    plt.close(fig)
    return all_angles, comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--widths', nargs='+', type=int, choices=(8, 24), default=[8, 24])
    parser.add_argument('--input-dir', type=Path, default=ROOT/'Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions', help='Four-region CSV directory')
    parser.add_argument('--single-input-dir', type=Path, default=ROOT/'Simulation_Results/RTL_proposed_Approx_t')
    parser.add_argument('--output-dir', type=Path, default=ROOT/'Results_Analysis/error_vs_distance')
    parser.add_argument('--distance', choices=('euclidean', 'x', 'y'), default='euclidean')
    parser.add_argument('--bins', type=int, default=30)
    parser.add_argument('--min-bin-samples', type=int, default=1, help='Minimum population per bin used for angle fitting')
    parser.add_argument('--max-points', type=int, default=0, help='0 plots every point (default)')
    parser.add_argument('-j', '--jobs', type=int, default=18, help='0 uses available CPUs; parallelize independent widths')
    parser.add_argument('--sample-cases', type=int, default=65536, help='Expected 24-bit mantissa-core sample count')
    parser.add_argument('--allow-partial', action='store_true', help='Allow sampled/incomplete inputs; label coverage explicitly')
    parser.add_argument('--beam-method', choices=['all-points', 'percentile'], default='all-points')
    parser.add_argument('--include-parallel',action='store_true',help='Include fixed-center parallel lanes, filtered to each lane own region')
    parser.add_argument('--parallel-input-dir',type=Path,default=ROOT/'Simulation_Results/RTL_proposed_Approx_t_Parallel_four_computation')
    parser.add_argument('--include-pipeline',action='store_true',help='Include own-region fixed-center pipelined lane results')
    parser.add_argument('--pipeline-input-dir',type=Path,default=ROOT/'Simulation_Results/RTL_proposed_Approx_t_prallel_four_computation_pipeline')
    parser.add_argument('--include-power-modes',action='store_true',help='Include high/low clock-enable power-mode own-region results')
    args = parser.parse_args()
    if min(args.bins, args.min_bin_samples) < 1 or args.max_points < 0 or args.jobs < 0:
        parser.error('Bin counts, minimum populations and point limits must be positive')
    widths = list(dict.fromkeys(args.widths))
    designs = {'single-tep': args.single_input_dir, 'four-regions': args.input_dir}
    if args.include_parallel:
        designs['four-computation']=args.parallel_input_dir
    if getattr(args,'include_pipeline',False):
        designs['four-computation-pipeline']=args.pipeline_input_dir
    if getattr(args,'include_power_modes',False):
        for mode in ('high','low'):
            designs['four-computation-pipeline-power-'+mode]=ROOT/'Simulation_Results/RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes'/mode
    for width in widths:
        for folder in designs.values():
            path = folder/f'results_w{width}_level0.csv'
            if not path.is_file():
                parser.error(f'Missing simulation results: {path}')
    all_angles, comparisons = [], []
    from run_testbenches import available_cpus
    workers = min(args.jobs or available_cpus(), len(widths))
    print(f'Plot analysis workers={workers}; beam method={args.beam_method}; all scatter points enabled={args.max_points==0}')
    tasks = [(width, args) for width in widths]
    if workers == 1:
        results = map(analyze_width, tasks)
        for angles, comparison in results:
            all_angles.extend(angles)
            comparisons.extend(comparison)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for angles, comparison in executor.map(analyze_width, tasks):
                all_angles.extend(angles)
                comparisons.extend(comparison)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir/f'beam_angles_{args.beam_method}.csv', all_angles)
    write_csv(args.output_dir/f'angle_comparison_{args.beam_method}.csv', comparisons)
    (args.output_dir/f'angle_definitions_{args.beam_method}.txt').write_text(
        'Distance uses each design/region own TEP (single center 1.5,1.5).\n'
        'Signed error (%) = 100*((f/S)-X*Y)/(X*Y), S=2^(WIDTH-1).\n'
        f'Beam method: {args.beam_method}. Default all-points encloses EVERY observed error.\n'
        'all-points angle is max(atan2(error,distance),0)-min(atan2(error,distance),0).\n'
        'No percentiles/bins/subsampling enter the all-points angle. Coverage is checked separately.\n'
        'Optional percentile method: fit sample-count-weighted least squares lines, with free intercepts, to\n'
        'the per-bin 5th and 95th percentiles. At least three populated bins required.\n'
        f'Bins={args.bins}; minimum samples/bin={args.min_bin_samples}.\n'
        'Opening angle = degrees(atan(upper slope)-atan(lower slope)).\n'
        'Axis units are fixed: error in percentage points, distance in normalized mantissa units.\n'
        'This descriptive angle changes if the axis units change; all plots use equal data-unit\n'
        'aspect and shared limits within each width. RMSE and intercepts are in beam_angles.csv.\n'
        'The percentile band describes 90% of samples per bin, not hard extrema or confidence.\n'
        'Pooled four-region fit combines all four populations at their local TEP distances.\n'
        'Each design fits its full supported distance range; no extrapolated-domain ranking.\n'
        'No hardware propagation angle is implied. No RTL simulations are run by this script.\n')
    print(f'Angles saved to {args.output_dir / f"beam_angles_{args.beam_method}.csv"}')
    print(f'Comparison saved to {args.output_dir / f"angle_comparison_{args.beam_method}.csv"}')


if __name__ == '__main__':
    main()
