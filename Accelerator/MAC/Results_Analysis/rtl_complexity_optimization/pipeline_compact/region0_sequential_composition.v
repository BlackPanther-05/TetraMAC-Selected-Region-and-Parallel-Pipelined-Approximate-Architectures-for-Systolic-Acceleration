// Three arithmetic register stages. A fourth register in the public lane
// packs the format. Every lane advances independently; rst is synchronous high.
module original #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input [17:0] proofproduct, input clk,rst,in_valid,
 input [WIDTH-1:0] x,y,
 output reg out_valid,
 output reg [2*WIDTH-1:0] product
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=RAW?0:((WIDTH==24)?WIDTH-9+REGION/2:WIDTH-8);
 localparam SY=RAW?0:((WIDTH==24)?WIDTH-9+REGION%2:WIDTH-8);
 localparam QX=RAW?WIDTH:WIDTH-SX, QY=RAW?WIDTH:WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=RAW?((REGION/2?3:1)<<(WIDTH-2)):(AX-4)*(SCALE>>2);
 localparam signed [N-1:0] CY=RAW?((REGION%2?3:1)<<(WIDTH-2)):(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}),ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX,dy=ye-CY;
 wire [N-1:0] mx=dx<0?-dx:dx,my=dy<0?-dy:dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 wire signed [N-1:0] wx=RAW?((REGION%2)?((xe<<1)+xe):xe):((AY==5)?((xe<<2)+xe):((xe<<3)-xe));
 wire signed [N-1:0] wy=RAW?((REGION/2)?((ye<<1)+ye):ye):((AX==5)?((ye<<2)+ye):((ye<<3)-ye));
 wire signed [N-1:0] base=RAW?(((wx+wy)<<(WIDTH-2))-CX*CY):(((wx+wy)<<(WIDTH-3))+OFFSET);
 // S1: quantized distances and corresponding full-precision base.
 reg [QX-1:0] qx1;
 reg [QY-1:0] qy1;
 reg signed [N-1:0] base1,base2;
 reg sub1,sub2,v1,v2;
 // S2: genuine internal multiplication boundary, not output delay registers.
 (* use_dsp="no" *) wire [QX+QY-1:0] multiply=proofproduct;
 reg [QX+QY-1:0] p2;
 wire [N-1:0] pe={{(N-QX-QY){1'b0}},p2};
 wire [N-1:0] magnitude=pe<<(SX+SY);
 wire [N-1:0] correction=magnitude^{N{sub2}};
 wire [N-1:0] carry_in={{(N-1){1'b0}},sub2};
 wire [N-1:0] csa_sum=base2^correction^carry_in;
 wire [N-1:0] csa_carry=((base2&correction)|(base2&carry_in)|(correction&carry_in))<<1;
 wire signed [N-1:0] result=csa_sum+csa_carry;
 // S3: sign restoration, CSA plus final addition, and scale conversion.
 always @(posedge clk) begin
  if(rst) begin
   v1<=0;v2<=0;out_valid<=0;product<=0;
   qx1<=0;qy1<=0;base1<=0;base2<=0;sub1<=0;sub2<=0;p2<=0;
  end else begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   qx1<=qx;qy1<=qy;base1<=base;sub1<=dx[N-1]^dy[N-1];
   p2<=multiply;base2<=base1;sub2<=sub1;
   product<=RAW?result:(result >>> (WIDTH-1-OUTPUT_FRAC));
  end
 end
 initial if(WIDTH<8 || REGION<0 || REGION>3 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
  $fatal(1,"Invalid pipeline kernel parameters");
endmodule
// Output-scaled FP32 Taylor pipeline: same three arithmetic stages.
// Other formats and parameter sets retain the previous implementation.
module pipeline_kernel #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input [17:0] proofproduct, input clk,rst,in_valid, input [WIDTH-1:0] x,y,
 output out_valid, output [2*WIDTH-1:0] product);
 generate if(WIDTH==24 && OUTPUT_FRAC==2 && RAW==0) begin : compact_fp32
  localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
  localparam SX=WIDTH-9+REGION/2,SY=WIDTH-9+REGION%2;
  // Retain the full public input range, including bit WIDTH-1.
  localparam QX=WIDTH-SX,QY=WIDTH-SY,RW=32;
  localparam [WIDTH-1:0] CX=(AX-4)*(1<<(WIDTH-3));
  localparam [WIDTH-1:0] CY=(AY-4)*(1<<(WIDTH-3));
  localparam [QX-1:0] KX=CX>>SX;
  localparam [QY-1:0] KY=CY>>SY;
  wire nx=x<CX,ny=y<CY;
  wire [QX-1:0] hx=x[WIDTH-1:SX]-KX;
  wire [QY-1:0] hy=y[WIDTH-1:SY]-KY;
  wire rx=nx?(~x[SX-1] | ~(|x[SX-2:0])):x[SX-1];
  wire ry=ny?(~y[SY-1] | ~(|y[SY-2:0])):y[SY-1];
  wire [QX-1:0] qx=(hx^{QX{nx}})+rx;
  wire [QY-1:0] qy=(hy^{QY{ny}})+ry;
  wire [RW-1:0] xe=x,ye=y;
  wire [RW-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
  wire [RW-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
  localparam [RW-1:0] OFFSET=(4*AX+4*AY-AX*AY)<<(WIDTH-3);
  wire [RW-1:0] base=wx+wy+OFFSET;
  reg [QX-1:0] qx1;
  reg [QY-1:0] qy1;
  reg [RW-1:0] base1,base2;
  reg sub1,sub2,v1,v2;
  reg [QX+QY-1:0] p2;
  reg valid3;
  reg [2*WIDTH-1:0] result3;
  (* use_dsp="no" *) wire [QX+QY-1:0] multiply=proofproduct;
  wire [RW-1:0] magnitude={{(RW-QX-QY){1'b0}},p2}<<(SX+SY-WIDTH+3);
  wire [RW-1:0] correction=magnitude^{RW{sub2}};
  wire [RW-1:0] result=base2+correction+sub2;
  always @(posedge clk) begin
   if(rst) begin
    qx1<=0;qy1<=0;base1<=0;base2<=0;sub1<=0;sub2<=0;
    p2<=0;v1<=0;v2<=0;valid3<=0;result3<=0;
   end else begin
    // S1: quantized distances and exact output-scaled Taylor base.
    qx1<=qx;qy1<=qy;base1<=base;sub1<=nx^ny;v1<=in_valid;
    // S2: original multiplication boundary and aligned metadata.
    p2<=multiply;base2<=base1;sub2<=sub1;v2<=v1;
    // S3: original correction/output boundary.
    result3<={{(2*WIDTH-RW){result[RW-1]}},result};valid3<=v2;
   end
  end
  assign product=result3;assign out_valid=valid3;
 end else begin : unchanged_parameters
  pipeline_kernel_wide #(WIDTH,REGION,OUTPUT_FRAC,RAW) core(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x(x),.y(y),
   .out_valid(out_valid),.product(product));
 end endgenerate
endmodule

// Three arithmetic register stages. A fourth register in the public lane
// packs the format. Every lane advances independently; rst is synchronous high.
module pipeline_kernel_wide #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input [17:0] proofproduct, input clk,rst,in_valid,
 input [WIDTH-1:0] x,y,
 output reg out_valid,
 output reg [2*WIDTH-1:0] product
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=RAW?0:((WIDTH==24)?WIDTH-9+REGION/2:WIDTH-8);
 localparam SY=RAW?0:((WIDTH==24)?WIDTH-9+REGION%2:WIDTH-8);
 localparam QX=RAW?WIDTH:WIDTH-SX, QY=RAW?WIDTH:WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=RAW?((REGION/2?3:1)<<(WIDTH-2)):(AX-4)*(SCALE>>2);
 localparam signed [N-1:0] CY=RAW?((REGION%2?3:1)<<(WIDTH-2)):(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}),ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX,dy=ye-CY;
 wire [N-1:0] mx=dx<0?-dx:dx,my=dy<0?-dy:dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 wire signed [N-1:0] wx=RAW?((REGION%2)?((xe<<1)+xe):xe):((AY==5)?((xe<<2)+xe):((xe<<3)-xe));
 wire signed [N-1:0] wy=RAW?((REGION/2)?((ye<<1)+ye):ye):((AX==5)?((ye<<2)+ye):((ye<<3)-ye));
 wire signed [N-1:0] base=RAW?(((wx+wy)<<(WIDTH-2))-CX*CY):(((wx+wy)<<(WIDTH-3))+OFFSET);
 // S1: quantized distances and corresponding full-precision base.
 reg [QX-1:0] qx1;
 reg [QY-1:0] qy1;
 reg signed [N-1:0] base1,base2;
 reg sub1,sub2,v1,v2;
 // S2: genuine internal multiplication boundary, not output delay registers.
 (* use_dsp="no" *) wire [QX+QY-1:0] multiply=proofproduct;
 reg [QX+QY-1:0] p2;
 wire [N-1:0] pe={{(N-QX-QY){1'b0}},p2};
 wire [N-1:0] magnitude=pe<<(SX+SY);
 wire [N-1:0] correction=magnitude^{N{sub2}};
 wire [N-1:0] carry_in={{(N-1){1'b0}},sub2};
 wire [N-1:0] csa_sum=base2^correction^carry_in;
 wire [N-1:0] csa_carry=((base2&correction)|(base2&carry_in)|(correction&carry_in))<<1;
 wire signed [N-1:0] result=csa_sum+csa_carry;
 // S3: sign restoration, CSA plus final addition, and scale conversion.
 always @(posedge clk) begin
  if(rst) begin
   v1<=0;v2<=0;out_valid<=0;product<=0;
   qx1<=0;qy1<=0;base1<=0;base2<=0;sub1<=0;sub2<=0;p2<=0;
  end else begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   qx1<=qx;qy1<=qy;base1<=base;sub1<=dx[N-1]^dy[N-1];
   p2<=multiply;base2<=base1;sub2<=sub1;
   product<=RAW?result:(result >>> (WIDTH-1-OUTPUT_FRAC));
  end
 end
 initial if(WIDTH<8 || REGION<0 || REGION>3 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
  $fatal(1,"Invalid pipeline kernel parameters");
endmodule

module proof(input clk,rst,v,input [23:0] x,y,input [17:0] pp,output mismatch);wire [47:0] a,b;wire va,vb;original #(24,0,2,0) gold(.clk(clk),.rst(rst),.in_valid(v),.x(x),.y(y),.product(a),.out_valid(va),.proofproduct(pp));pipeline_kernel #(24,0,2,0) gate(.clk(clk),.rst(rst),.in_valid(v),.x(x),.y(y),.product(b),.out_valid(vb),.proofproduct(pp));assign mismatch=(|(a^b))|(va^vb);endmodule
