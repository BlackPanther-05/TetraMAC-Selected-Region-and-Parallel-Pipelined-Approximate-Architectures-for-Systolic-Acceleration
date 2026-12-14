// FORMAT: 0 unsigned, 1 signed, 2 fixed, 3 E4M3FN, 4 binary32, 5 normalized.
// Four registered stages; no backpressure. Consume every out_valid result.
module pipeline_lane #(parameter LOCAL_TEP=0, FORMAT=0, WIDTH=8, REGION=0, DEC_POINT_POS=4,
 parameter IB=(FORMAT==5?WIDTH-1:WIDTH), OB=((FORMAT==3||FORMAT==4)?WIDTH:2*WIDTH))(
 input clk,rst,in_valid, input [IB-1:0] A,B,
 output reg out_valid, output reg [OB-1:0] R
);
 localparam FLOAT=(FORMAT==3||FORMAT==4);
 localparam CW=(FORMAT==4)?24:WIDTH;
 localparam CF=(FORMAT==4)?2:0;
 reg [IB-1:0] ad[0:2],bd[0:2];
 integer j;
 always @(posedge clk) begin
  if(rst) for(j=0;j<3;j=j+1) begin ad[j]<=0;bd[j]<=0;end
  else begin
   ad[0]<=A;bd[0]<=B;
   for(j=1;j<3;j=j+1) begin ad[j]<=ad[j-1];bd[j]<=bd[j-1];end
  end
 end
 wire [2*CW-1:0] p3;
 wire v3;
 wire [OB-1:0] packed_result;
 generate if(FLOAT) begin : floating
  localparam EB=(FORMAT==4)?8:4, FB=(FORMAT==4)?23:3;
  localparam BIAS=(FORMAT==4)?127:7;
  wire [CW-2:0] nx,ny;
  wire [EB+5:0] metadata;
  reg [EB+5:0] md[0:2];
  reg [2:0] mv;
  integer m;
  always @(posedge clk) begin
   if(rst) begin mv<=0;for(m=0;m<3;m=m+1) md[m]<=0;end
   else begin
    mv<={mv[1:0],in_valid};
    if(in_valid) md[0]<=metadata;
    for(m=1;m<3;m=m+1) if(mv[m-1]) md[m]<=md[m-1];
   end
  end
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   prepare(.A(A),.B(B),.core_product({(2*CW){1'b0}}),.norm_x(nx),.norm_y(ny),.metadata_in({(EB+6){1'b0}}),.metadata_out(metadata),.R());
  pipeline_kernel #(.LOCAL_TEP(LOCAL_TEP),.WIDTH(CW),.REGION(REGION),.OUTPUT_FRAC(CF)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x({1'b0,nx}),.y({1'b0,ny}),.out_valid(v3),.product(p3));
  pipeline_float_codec #(.USE_METADATA(LOCAL_TEP),.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   finish(.A(ad[2]),.B(bd[2]),.core_product(p3),.norm_x(),.norm_y(),.metadata_in(md[2]),.metadata_out(),.R(packed_result));
 end else if(FORMAT==5) begin : normalized
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x({1'b0,A}),.y({1'b0,B}),.out_valid(v3),.product(p3));
  assign packed_result=p3;
 end else begin : integer_format
  wire [WIDTH-1:0] ma=(FORMAT!=0 && A[WIDTH-1])?(~A+1'b1):A;
  wire [WIDTH-1:0] mb=(FORMAT!=0 && B[WIDTH-1])?(~B+1'b1):B;
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION),.RAW(1)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x(ma),.y(mb),.out_valid(v3),.product(p3));
  wire [2*WIDTH-1:0] rounded;
  if(FORMAT==2 && DEC_POINT_POS>0) begin : fixed_round
   wire sticky;
   if(DEC_POINT_POS>1) assign sticky=|p3[DEC_POINT_POS-2:0];
   else assign sticky=0;
   wire inc=p3[DEC_POINT_POS-1] && (sticky || p3[DEC_POINT_POS]);
   assign rounded=(p3>>DEC_POINT_POS)+inc;
  end else assign rounded=p3;
  assign packed_result=(FORMAT!=0 && (ad[2][IB-1]^bd[2][IB-1]))?(~rounded+1'b1):rounded;
 end endgenerate
 always @(posedge clk) begin
  if(rst) begin out_valid<=0;R<=0;end
  else begin out_valid<=v3;R<=packed_result;end
 end
 initial begin
  if(FORMAT<0 || FORMAT>5 || (FORMAT==3 && WIDTH!=8) || (FORMAT==4 && WIDTH!=32))
   $fatal(1,"Invalid pipeline format/width");
  if(FORMAT==2 && (DEC_POINT_POS<0 || DEC_POINT_POS>=2*WIDTH))
   $fatal(1,"Invalid fixed-point fractional width");
 end
endmodule
