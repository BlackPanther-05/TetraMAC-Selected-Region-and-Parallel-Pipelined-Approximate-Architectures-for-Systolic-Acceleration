// Fixed-center Taylor identity with independently quantized signed distances.
// Width 8 uses exact distances. Width 24 keeps the established fine/coarse
// steps for each center. Wide distances make out-of-region inputs well-defined.
module original #(parameter WIDTH=8, OUTPUT_FRAC=0, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=(WIDTH==24)?(WIDTH-9+REGION/2):(WIDTH-8);
 localparam SY=(WIDTH==24)?(WIDTH-9+REGION%2):(WIDTH-8);
 localparam QX=WIDTH-SX, QY=WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=(AX-4)*(SCALE>>2), CY=(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}), ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX, dy=ye-CY;
 wire [N-1:0] mx=dx<0 ? -dx : dx, my=dy<0 ? -dy : dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 (* use_dsp="no" *) wire [QX+QY-1:0] small_product=qx*qy;
 wire signed [N-1:0] pe=$signed({1'b0,small_product});
 wire signed [N-1:0] magnitude=pe<<(SX+SY);
 wire signed [N-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
 wire signed [N-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
 wire signed [N-1:0] base=((wx+wy)<<(WIDTH-3))+OFFSET;
 wire signed [N-1:0] result=base+((dx[N-1]^dy[N-1]) ? -magnitude : magnitude);
 assign f=result >>> (WIDTH-1-OUTPUT_FRAC);
 initial begin
  if(WIDTH<8 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1 || REGION<0 || REGION>3)
   $fatal(1,"Invalid fixed-region kernel parameters");
 end
endmodule

// Retain all fractional precision while evaluating qualified FP32 terms
// directly in output units. The fallback preserves other parameter sets.
module approx_t_guarded #(parameter WIDTH=8, OUTPUT_FRAC=0, REGION=0)(
 input [WIDTH-2:0] x,y, output [2*WIDTH-1:0] f);
 generate if(WIDTH==24 && OUTPUT_FRAC==2) begin : compact_fp32
  localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
  localparam SX=WIDTH-9+REGION/2, SY=WIDTH-9+REGION%2;
  localparam QX=WIDTH-SX-1,QY=WIDTH-SY-1;
  localparam signed [WIDTH-1:0] CX=(AX-4)*(1<<(WIDTH-3));
  localparam signed [WIDTH-1:0] CY=(AY-4)*(1<<(WIDTH-3));
  // Quantize before absolute-value conversion. Centers are exact multiples
  // of the quantizer step; only retained high bits and round/sticky are needed.
  wire nx=x<CX,ny=y<CY;
  localparam [QX-1:0] KX=CX>>SX;
  localparam [QY-1:0] KY=CY>>SY;
  wire [QX-1:0] hx=x[WIDTH-2:SX]-KX;
  wire [QY-1:0] hy=y[WIDTH-2:SY]-KY;
  wire rx=nx?(~x[SX-1] | ~(|x[SX-2:0])):x[SX-1];
  wire ry=ny?(~y[SY-1] | ~(|y[SY-2:0])):y[SY-1];
  wire [QX-1:0] qx=(hx^{QX{nx}})+rx;
  wire [QY-1:0] qy=(hy^{QY{ny}})+ry;
  (* use_dsp="no" *) wire [QX+QY-1:0] p=qx*qy;
  // Every old full-product term is a multiple of 2^(WIDTH-3).
  // Divide that common factor before addition: no rounding is introduced.
  localparam RW=32;
  wire [RW-1:0] xe=x,ye=y;
  wire [RW-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
  wire [RW-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
  localparam [RW-1:0] OFFSET=(4*AX+4*AY-AX*AY)<<(WIDTH-3);
  wire [RW-1:0] magnitude={{(RW-QX-QY){1'b0}},p}<<(SX+SY-WIDTH+3);
  wire sub=nx^ny;
  wire [RW-1:0] correction=magnitude^{RW{sub}};
  wire [RW-1:0] cin={{(RW-1){1'b0}},sub};
  wire [RW-1:0] result=wx+wy+OFFSET+correction+cin;
  assign f={{(2*WIDTH-RW){result[RW-1]}},result};
 end else begin : unchanged_parameters
  approx_t_guarded_wide #(WIDTH,OUTPUT_FRAC,REGION) core(x,y,f);
 end endgenerate
endmodule

module approx_t_guarded_wide #(parameter WIDTH=8, OUTPUT_FRAC=0, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=(WIDTH==24)?(WIDTH-9+REGION/2):(WIDTH-8);
 localparam SY=(WIDTH==24)?(WIDTH-9+REGION%2):(WIDTH-8);
 localparam QX=WIDTH-SX, QY=WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=(AX-4)*(SCALE>>2), CY=(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}), ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX, dy=ye-CY;
 wire [N-1:0] mx=dx<0 ? -dx : dx, my=dy<0 ? -dy : dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 (* use_dsp="no" *) wire [QX+QY-1:0] small_product=qx*qy;
 wire signed [N-1:0] pe=$signed({1'b0,small_product});
 wire signed [N-1:0] magnitude=pe<<(SX+SY);
 wire signed [N-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
 wire signed [N-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
 wire signed [N-1:0] base=((wx+wy)<<(WIDTH-3))+OFFSET;
 wire signed [N-1:0] result=base+((dx[N-1]^dy[N-1]) ? -magnitude : magnitude);
 assign f=result >>> (WIDTH-1-OUTPUT_FRAC);
 initial begin
  if(WIDTH<8 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1 || REGION<0 || REGION>3)
   $fatal(1,"Invalid fixed-region kernel parameters");
 end
endmodule


module proof(input [22:0] x,y,output mismatch);wire [47:0] a,b;original #(24,2,2) gold(x,y,a);approx_t_guarded #(24,2,2) gate(x,y,b);assign mismatch=|(a^b);endmodule
