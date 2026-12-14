// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t_lane remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module four_region_float_mul #(
 parameter REGION=0, EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 output reg [EB+FB:0] R
);
 localparam EW=EB+2;
 localparam PW=CW+CF+1;
 localparam DROP=CW-1+CF-FB;
 localparam PAD=CW-1-FB;
 localparam SHIFTW=$clog2(PW+1);
 localparam signed [EW-1:0] MIN_E=1-BIAS;
 localparam signed [EW-1:0] MAX_E=(FINITE_ONLY ? ((1<<EB)-1) : ((1<<EB)-2))-BIAS;
 localparam [EB-1:0] EXP_MAX={EB{1'b1}};
 localparam [EB+FB:0] CANON_NAN=FINITE_ONLY ? {1'b0,{EB{1'b1}},{FB{1'b1}}}
                                                        : {1'b0,{EB{1'b1}},1'b1,{(FB-1){1'b0}}};
 wire sign_r=A[EB+FB]^B[EB+FB];
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 // Only subnormal fractions traverse the leading-zero shift network.
 // Normal mantissas bypass it; exponent bits no longer ripple through it.
 wire normal_a=|ea,normal_b=|eb;
 wire [CW-1:0] sa,sb;
 generate if(PAD==0) begin : no_padding
  assign sa={1'b0,fa};assign sb={1'b0,fb};
 end else begin : with_padding
  assign sa={1'b0,fa,{PAD{1'b0}}};assign sb={1'b0,fb,{PAD{1'b0}}};
 end endgenerate
 localparam ZW=$clog2(CW);
 wire [ZW-1:0] sub_za,sub_zb;
 wire [CW-1:0] sub_na,sub_nb;
 four_region_normalize #(CW) an(sa,sub_na,sub_za),bn(sb,sub_nb,sub_zb);
 wire [CW-1:0] na=normal_a?{1'b1,sa[CW-2:0]}:sub_na;
 wire [CW-1:0] nb=normal_b?{1'b1,sb[CW-2:0]}:sub_nb;
 wire [ZW-1:0] za=normal_a?{ZW{1'b0}}:sub_za;
 wire [ZW-1:0] zb=normal_b?{ZW{1'b0}}:sub_zb;
 // Biased product exponent before product normalization:
 // effective_ea + effective_eb - BIAS - za - zb.
 // Compress five operands before one carry-propagating addition. The two
 // complements are balanced by +2 in the constant, avoiding serial negations.
 wire [EW-1:0] e0={{(EW-EB){1'b0}},(normal_a?ea:{{(EB-1){1'b0}},1'b1})};
 wire [EW-1:0] e1={{(EW-EB){1'b0}},(normal_b?eb:{{(EB-1){1'b0}},1'b1})};
 wire [EW-1:0] e2=~{{(EW-ZW){1'b0}},za};
 wire [EW-1:0] e3=~{{(EW-ZW){1'b0}},zb};
 localparam [EW-1:0] E_CONST=2-BIAS;
 wire [EW-1:0] es0=e0^e1^e2;
 wire [EW-1:0] ec0=((e0&e1)|(e0&e2)|(e1&e2))<<1;
 wire [EW-1:0] es1=es0^e3^E_CONST;
 wire [EW-1:0] ec1=((es0&e3)|(es0&E_CONST)|(e3&E_CONST))<<1;
 wire [EW-1:0] es2=ec0^es1^ec1;
 wire [EW-1:0] ec2=((ec0&es1)|(ec0&ec1)|(es1&ec1))<<1;
 wire signed [EW-1:0] biased_base=es2+ec2;
 wire signed [EW-1:0] biased_plus1=biased_base+1'b1;
 wire signed [EW-1:0] biased_plus2=biased_base+2'd2;
 wire [2*CW-1:0] core_product;
 generate if(CF==0) begin : native_precision
  approx_t_lane #(.WIDTH(CW),.REGION(REGION)) core(.x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end else begin : guarded_precision
  approx_t_guarded #(.REGION(REGION),.WIDTH(CW),.OUTPUT_FRAC(CF)) core(
   .x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end endgenerate
 wire [PW-1:0] product=core_product[PW-1:0];
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
 // Fused right-shift-jam: product normalization and gradual-underflow
 // shifts compose to max(normalization_bit, 1-biased_base). For base<1,
 // the entire shift depends only on the exponent path, not on product MSB.
 wire underflow_base=biased_base < 1;
 wire signed [EW-1:0] deficit=1-biased_base;
 wire [SHIFTW-1:0] subshift=(deficit>=PW)?PW:deficit[SHIFTW-1:0];
 wire [PW-1:0] sub_product=jam(product,subshift);
 wire [PW-1:0] normal_product=product[PW-1]?jam(product,1):product;
 wire [PW-1:0] p=underflow_base?sub_product:normal_product;
 wire increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
 // Derive carry/hidden-bit decisions with reductions instead of waiting for
 // the full significand incrementer to propagate into the exponent path.
 wire round_carry=increment && (&p[FB+DROP:DROP]);
 wire result_hidden=p[FB+DROP] || (increment && (&p[FB+DROP-1:DROP]));
 wire [FB:0] fraction_sum={1'b0,p[FB+DROP-1:DROP]}+increment;
 wire [FB-1:0] fraction=round_carry?{FB{1'b0}}:fraction_sum[FB-1:0];
 wire signed [EW-1:0] exponent_no_round=underflow_base?1:(product[PW-1]?biased_plus1:biased_base);
 wire signed [EW-1:0] exponent_with_round=underflow_base?2:(product[PW-1]?biased_plus2:biased_plus1);
 wire signed [EW-1:0] exponent=round_carry?exponent_with_round:exponent_no_round;
 wire [EB-1:0] encoded_exp=result_hidden?exponent[EB-1:0]:{EB{1'b0}};
 localparam signed [EW-1:0] MAX_ENCODED=(FINITE_ONLY?((1<<EB)-1):((1<<EB)-2));
 always @* begin
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((result_hidden && exponent>MAX_ENCODED) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(result_hidden && exponent>MAX_ENCODED) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(zero_a || zero_b) R={sign_r,{(EB+FB){1'b0}}};
  if(inf_a || inf_b) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(nan_a || nan_b || (inf_a&&zero_b) || (inf_b&&zero_a)) R=CANON_NAN;
 end
endmodule
