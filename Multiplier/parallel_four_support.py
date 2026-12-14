"""Independent fixed-center references and CSV conversion for four-output RTL."""
import csv
import math
from pathlib import Path
from format_reference import float_product, numeric, parts, pack


def core_product(x, y, width, lane, output_frac=0):
    s=1 << (width-1)
    cx=(1 if lane//2==0 else 3)*s//4
    cy=(1 if lane%2==0 else 3)*s//4
    sx=width-9+lane//2 if width==24 else width-8
    sy=width-9+lane%2 if width==24 else width-8
    dx,dy=x-cx,y-cy
    qx=(abs(dx)+(1 << (sx-1) if sx else 0)) >> sx
    qy=(abs(dy)+(1 << (sy-1) if sy else 0)) >> sy
    base=(s+cy)*(s+x)+(s+cx)*(s+y)-(s+cx)*(s+cy)
    correction=(qx*qy) << (sx+sy)
    return (base+(-correction if dx*dy<0 else correction)) >> (width-1-output_frac)


def expected_bits(a,b,fmt,lane):
    if fmt=='Unsigned_int': return a*b
    if fmt in ('Signed_int','Fixed_point'):
        from format_reference import rshift_rne
        sa=a-256 if a&128 else a; sb=b-256 if b&128 else b
        p=sa*sb
        m=abs(p) if fmt=='Signed_int' else rshift_rne(abs(p),4)
        return (-m if p<0 else m)&65535
    if fmt=='FP8_E4M3': return float_product(a,b,4,3,True)
    sa,ka,ma,ea=parts(a,8,23); sb,kb,mb,eb=parts(b,8,23)
    if ka!='finite' or kb!='finite': return float_product(a,b)
    za,zb=24-ma.bit_length(),24-mb.bit_length()
    p=core_product((ma<<za)-(1<<23),(mb<<zb)-(1<<23),24,lane,2)
    return pack(sa^sb,p,ea-za+23+eb-zb+23-25,8,23)


def decode(v,fmt,output=False):
    if fmt=='Floating_point': return numeric(v,8,23)
    if fmt=='FP8_E4M3': return numeric(v,4,3,True)
    if fmt=='Unsigned_int': return v
    bits=16 if output else 8
    v=v-(1<<bits) if v&(1<<(bits-1)) else v
    return v/16 if fmt=='Fixed_point' else v


def convert_and_validate(path,fmt):
    """Keep raw bits and lane identity; add existing analysis columns atomically."""
    path=Path(path); temporary=path.with_suffix('.converted.csv')
    counts=[0]*4; errors=[0]*4
    with path.open() as source, temporary.open('w',newline='') as output:
        reader=csv.DictReader(source)
        fields=['Test','A','B','Acc_Result','Approx_Result','Error_Bias','Relative_Error','A_bits','B_bits','R_bits','Lane']
        writer=csv.DictWriter(output,fieldnames=fields);writer.writeheader()
        for row in reader:
            lane=int(row['Lane']);a,b,r=(int(row[k],16) for k in ('A_bits','B_bits','R_bits'))
            counts[lane]+=1; errors[lane]+=r!=expected_bits(a,b,fmt,lane)
            av,bv,rv=decode(a,fmt),decode(b,fmt),decode(r,fmt,True)
            exact=av*bv;err=rv-exact
            writer.writerow(dict(Test=row['Test'],A=av,B=bv,Acc_Result=exact,Approx_Result=rv,
                Error_Bias=err,Relative_Error=err/exact if exact and math.isfinite(exact) else 0,
                A_bits=row['A_bits'],B_bits=row['B_bits'],R_bits=row['R_bits'],Lane=lane))
    temporary.replace(path)
    if any(errors): raise ValueError(f'Independent lane model mismatches: {errors}')
    if len(set(counts))!=1 or not all(counts): raise ValueError(f'Incomplete lanes: {counts}')
    return dict(parallel_lanes=4,model_mismatches=sum(errors),pairs_per_lane=counts[0],parallel_input_steps=counts[0],
                reference_note='Four fixed-center lane models; FP32 is approximate')


def validate_core(path,width):
    counts=[0]*4; bad=0
    with open(path) as stream:
        for row in csv.DictReader(stream):
            lane=int(row['Lane']); counts[lane]+=1
            x,y,r=(int(row[k],2) for k in ('x_bin','y_bin','f_approx_bin'))
            bad+=r!=core_product(x,y,width,lane)
    if bad or len(set(counts))!=1 or not all(counts):
        raise ValueError(f'Core lane validation failed: mismatches={bad}, counts={counts}')
    return dict(parallel_lanes=4,model_mismatches=bad,pairs_per_lane=counts[0],parallel_input_steps=counts[0])


def lane_report(path, fmt, output_dir, core_width=None):
    """Separate each lane's CSV and metrics, retaining combined files for totals."""
    from results_analysis import error_metrics
    from format_reference import format_metrics
    output_dir=Path(output_dir);output_dir.mkdir(parents=True,exist_ok=True)
    paths=[output_dir/f'lane{i}.csv' for i in range(4)]
    streams=[p.open('w',newline='') for p in paths]
    try:
        with open(path) as source:
            reader=csv.DictReader(source)
            writers=[csv.DictWriter(s,fieldnames=reader.fieldnames) for s in streams]
            for w in writers:w.writeheader()
            for row in reader:writers[int(row['Lane'])].writerow(row)
    finally:
        for s in streams:s.close()
    metrics=[]
    for lane,p in enumerate(paths):
        row=dict(lane=lane,center_x=1.25+.5*(lane//2),center_y=1.25+.5*(lane%2),format=fmt,
                 domain='Entire operand domain; fixed center per lane',csv_file=str(p))
        row.update(error_metrics(p));row.update(format_metrics(p,fmt))
        metrics.append(row)
    with (output_dir/'lane_comparison.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(metrics[0]));writer.writeheader();writer.writerows(metrics)
    return str(output_dir/'lane_comparison.csv')
