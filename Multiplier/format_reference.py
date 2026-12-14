"""Integer-only rounded format references and an independent four-region model."""

def rshift_rne(value, shift):
    if shift <= 0:
        return value << -shift
    whole, rem = divmod(value, 1 << shift)
    half = 1 << (shift-1)
    return whole + (rem > half or (rem == half and whole & 1))


def parts(bits, eb, fb, finite_only=False):
    sign = bits >> (eb+fb)
    exponent = (bits >> fb) & ((1 << eb)-1)
    fraction = bits & ((1 << fb)-1)
    bias = (1 << (eb-1))-1
    if exponent == (1 << eb)-1:
        if finite_only:
            if fraction == (1 << fb)-1:
                return sign, 'nan', 0, 0
        else:
            return sign, 'nan' if fraction else 'inf', 0, 0
    if exponent == 0:
        return sign, 'zero' if fraction == 0 else 'finite', fraction, 1-bias-fb
    return sign, 'finite', (1 << fb)+fraction, exponent-bias-fb


def pack(sign, mantissa, exponent, eb, fb, finite_only=False):
    sign_field = sign << (eb+fb)
    if not mantissa:
        return sign_field
    bias=(1 << (eb-1))-1
    e = mantissa.bit_length()-1+exponent
    if e < 1-bias:
        rounded=rshift_rne(mantissa, (1-bias-fb)-exponent)
        return sign_field+rounded  # Includes rounding into the minimum normal.
    rounded=rshift_rne(mantissa,mantissa.bit_length()-1-fb)
    if rounded >= (1 << (fb+1)):
        rounded >>= 1
        e += 1
    encoded=e+bias
    if finite_only:
        maximum=(((1 << eb)-1) << fb)+((1 << fb)-2)
        value=(encoded << fb)+(rounded-(1 << fb))
        return sign_field | min(value,maximum)
    if encoded >= (1 << eb)-1:
        return sign_field | (((1 << eb)-1) << fb)
    return sign_field | (encoded << fb) | (rounded-(1 << fb))


def float_product(a,b,eb=8,fb=23,finite_only=False,approximate=False):
    sa,ka,ma,ea=parts(a,eb,fb,finite_only)
    sb,kb,mb,ebias=parts(b,eb,fb,finite_only)
    sign=sa^sb
    canonical=(((1 << eb)-1) << fb)+((1 << fb)-1 if finite_only else 1 << (fb-1))
    if 'nan' in (ka,kb) or ('inf' in (ka,kb) and 'zero' in (ka,kb)):
        return canonical
    if 'inf' in (ka,kb):
        return (sign << (eb+fb)) | (((1 << eb)-1) << fb)
    if 'zero' in (ka,kb):
        return sign << (eb+fb)
    if not approximate or finite_only:
        return pack(sign,ma*mb,ea+ebias,eb,fb,finite_only)
    # Reconstruct the approximate normalized Taylor expression using integers.
    scale=1 << 23
    shift_a=24-ma.bit_length(); shift_b=24-mb.bit_length()
    xa=(ma << shift_a)-scale; yb=(mb << shift_b)-scale
    cx=scale//4 if xa < scale//2 else 3*scale//4
    cy=scale//4 if yb < scale//2 else 3*scale//4
    dx,dy=xa-cx,yb-cy
    hx=1 << (15 if xa < scale//2 else 16)
    hy=1 << (15 if yb < scale//2 else 16)
    qx=(abs(dx)+hx//2)//hx; qy=(abs(dy)+hy//2)//hy
    base=(scale+cy)*(scale+xa)+(scale+cx)*(scale+yb)-(scale+cx)*(scale+cy)
    corr=qx*qy*hx*hy
    numerator=base+(-corr if dx*dy < 0 else corr)
    # Preserve two additional fractional core bits, exactly matching its contract.
    magnitude=numerator >> 21
    exponent=ea-shift_a+23 + ebias-shift_b+23-25
    return pack(sign,magnitude,exponent,eb,fb,False)


def numeric(bits, eb, fb, finite_only=False):
    sign,kind,mantissa,exponent=parts(bits,eb,fb,finite_only)
    if kind=='nan': return float('nan')
    if kind=='inf': return -float('inf') if sign else float('inf')
    return (-1 if sign else 1)*mantissa*(2.0**exponent)


def format_metrics(path, fmt):
    """Compare every recorded implementation with the same rounded format target."""
    import csv
    import math
    formats=('Unsigned_int','Signed_int','Fixed_point','Floating_point','FP8_E4M3')
    if fmt not in formats:
        return {}
    total=bad=relative_n=zero_bad=nonfinite_output=invalid=normal_n=0
    relative=normal_error=0.
    with open(path) as stream:
        reader=csv.DictReader(stream)
        if not {'A_bits','B_bits','R_bits'}.issubset(reader.fieldnames or []):
            return dict(rounded_reference_status='unavailable: rerun bench to record bits')
        for row in reader:
            total+=1
            try:
                a,b,r=(int(row[key],16) for key in ('A_bits','B_bits','R_bits'))
            except (ValueError,TypeError):
                invalid+=1;bad+=1
                continue
            if fmt in ('Unsigned_int','Signed_int','Fixed_point'):
                sa=a-256 if fmt!='Unsigned_int' and a&128 else a
                sb=b-256 if fmt!='Unsigned_int' and b&128 else b
                p=sa*sb
                q=abs(p) if fmt!='Fixed_point' else rshift_rne(abs(p),4)
                target=(-q if p<0 else q)&65535
                expected=target-65536 if fmt!='Unsigned_int' and target&32768 else target
                observed=r-65536 if fmt!='Unsigned_int' and r&32768 else r
                same=r==target
            else:
                eb,fb,fn=(8,23,False) if fmt=='Floating_point' else (4,3,True)
                target=float_product(a,b,eb,fb,fn)
                expected,observed=numeric(target,eb,fb,fn),numeric(r,eb,fb,fn)
                same=(math.isnan(expected) and math.isnan(observed)) or r==target
                if fmt=='Floating_point' and 0<((target>>23)&255)<255 and math.isfinite(observed):
                    real_product=numeric(a,eb,fb)*numeric(b,eb,fb)
                    if real_product:
                        normal_n+=1;normal_error+=100*abs(observed-real_product)/abs(real_product)
            bad+=not same
            if not math.isfinite(expected):
                continue
            if not math.isfinite(observed):
                nonfinite_output+=1
                continue
            if expected:
                relative+=abs(observed-expected)/abs(expected);relative_n+=1
            elif observed:
                zero_bad+=1
    return dict(rounded_reference_status='available: RNE; FP8 finite saturation',
                rounded_tested_pairs=total,rounded_mismatch_pct=100*bad/total if total else '',
                rounded_mape_pct=100*relative/relative_n if relative_n else '',
                rounded_relative_samples=relative_n,rounded_zero_reference_errors=zero_bad,
                rounded_nonfinite_output_rows=nonfinite_output,rounded_invalid_rows=invalid,
                normal_fp32_pairs=normal_n,normal_fp32_mape_pct=normal_error/normal_n if normal_n else '')
