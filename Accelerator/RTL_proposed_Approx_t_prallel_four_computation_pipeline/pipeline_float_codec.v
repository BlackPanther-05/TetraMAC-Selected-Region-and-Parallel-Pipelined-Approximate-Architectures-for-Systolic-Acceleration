// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t_lane remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module pipeline_float_codec #(
 parameter USE_METADATA=0, REGION=0, EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 input [2*CW-1:0] core_product,
 input [EB+5:0] metadata_in,
 output [EB+5:0] metadata_out,
 output [CW-2:0] norm_x,norm_y,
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
 wire sign_r=USE_METADATA?metadata_in[EW+3]:(A[EB+FB]^B[EB+FB]);
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 wire [CW-1:0] sa={(|ea),fa,{PAD{1'b0}}};
 wire [CW-1:0] sb={(|eb),fb,{PAD{1'b0}}};
 wire [$clog2(CW)-1:0] za,zb;
 wire [CW-1:0] na,nb;
 four_region_normalize #(CW) an(sa,na,za),bn(sb,nb,zb);
 wire signed [EW-1:0] exp_a=$signed({1'b0,ea})-BIAS+((|ea)?0:1)-$signed({1'b0,za});
 wire signed [EW-1:0] exp_b=$signed({1'b0,eb})-BIAS+((|eb)?0:1)-$signed({1'b0,zb});
 assign norm_x=na[CW-2:0],norm_y=nb[CW-2:0];
 wire [EW-1:0] exponent_sum=exp_a+exp_b;
 wire is_zero=USE_METADATA?metadata_in[EW+2]:(zero_a||zero_b);
 wire is_inf=USE_METADATA?metadata_in[EW+1]:(inf_a||inf_b);
 wire is_nan=USE_METADATA?metadata_in[EW]:(nan_a||nan_b||(inf_a&&zero_b)||(inf_b&&zero_a));
 assign metadata_out={sign_r,is_zero,is_inf,is_nan,exponent_sum};
 wire [PW-1:0] product=core_product[PW-1:0];
 // Constant-distance shift-and-jam stages avoid one amount comparator
 // per product bit. Saturating distances preserve sticky for any width.
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer stage;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   shifted=value;lost=0;
   for(stage=0;stage<SHIFTW;stage=stage+1) begin
    if(amount[stage]) begin
     if((1<<stage)>=PW) shifted={{(PW-1){1'b0}},(|shifted)};
     else begin
      lost=|(shifted << (PW-(1<<stage)));
      shifted=shifted >> (1<<stage);
      shifted[0]=shifted[0]|lost;
     end
    end
   end
   jam=shifted;
  end
 endfunction
 reg signed [EW-1:0] exponent;
 reg [PW-1:0] p;
 reg [FB+1:0] rounded;
 reg increment;
 reg [FB-1:0] fraction;
 reg [EB-1:0] encoded_exp;
 reg [SHIFTW-1:0] subshift;
 reg signed [EW-1:0] deficit;
 always @* begin
  exponent=USE_METADATA?$signed(metadata_in[EW-1:0]):$signed(exponent_sum);
  p=product;
  if(product[PW-1]) begin p=jam(product,1);exponent=exponent+1;end
  subshift=0;
  deficit=MIN_E-exponent;
  if(exponent < MIN_E) begin
   subshift=(deficit>=PW) ? PW : deficit[SHIFTW-1:0];
   p=jam(p,subshift);
   exponent=1-BIAS;
  end
  increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
  rounded=(p>>DROP)+increment;
  if(rounded[FB+1]) begin rounded=rounded>>1;exponent=exponent+1;end
  fraction=rounded[FB-1:0];
  encoded_exp=rounded[FB] ? exponent+BIAS : 0;
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((rounded[FB] && exponent>MAX_E) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(rounded[FB] && exponent>MAX_E) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(is_zero) R={sign_r,{(EB+FB){1'b0}}};
  if(is_inf) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(is_nan) R=CANON_NAN;
 end
endmodule
