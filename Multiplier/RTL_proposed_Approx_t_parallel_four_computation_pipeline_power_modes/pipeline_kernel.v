// Three arithmetic register stages. A fourth register in the public lane
// packs the format. Every lane advances independently; rst is synchronous high.
module pipeline_kernel #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input clk,rst,ce,in_valid,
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
 (* use_dsp="no" *) wire [QX+QY-1:0] multiply=qx1*qy1;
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
  end else if(ce) begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   qx1<=qx;qy1<=qy;base1<=base;sub1<=dx[N-1]^dy[N-1];
   p2<=multiply;base2<=base1;sub2<=sub1;
   product<=RAW?result:(result >>> (WIDTH-1-OUTPUT_FRAC));
  end
 end
 initial if(WIDTH<8 || REGION<0 || REGION>3 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
  $fatal(1,"Invalid pipeline kernel parameters");
endmodule
