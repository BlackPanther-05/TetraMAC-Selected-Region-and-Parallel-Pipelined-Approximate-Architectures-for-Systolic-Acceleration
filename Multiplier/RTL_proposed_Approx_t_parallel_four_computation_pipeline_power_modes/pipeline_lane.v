// FORMAT: 0 unsigned, 1 signed, 2 fixed, 3 E4M3FN, 4 binary32, 5 normalized.
// Advance on ce only. out_valid is a one-global-cycle pulse per completion.
// Inactive arithmetic and metadata hold state; source must respect in_ready.
module pipeline_lane #(parameter FORMAT=0, WIDTH=8, REGION=0, DEC_POINT_POS=4,
 parameter IB=(FORMAT==5?WIDTH-1:WIDTH), OB=((FORMAT==3||FORMAT==4)?WIDTH:2*WIDTH))(
 input clk,rst,ce,in_valid, input [IB-1:0] A,B,
 output reg out_valid, output reg [OB-1:0] R
);
 localparam FLOAT=(FORMAT==3||FORMAT==4);
 localparam CW=(FORMAT==4)?24:WIDTH;
 localparam CF=(FORMAT==4)?2:0;
 reg [IB-1:0] ad[0:2],bd[0:2];
 wire [IB-1:0] aa=(ce && in_valid)?A:ad[0];
 wire [IB-1:0] bb=(ce && in_valid)?B:bd[0];
 integer j;
 always @(posedge clk) begin
  if(rst) for(j=0;j<3;j=j+1) begin ad[j]<=0;bd[j]<=0;end
  else if(ce) begin
   ad[0]<=aa;bd[0]<=bb;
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
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   prepare(.A(aa),.B(bb),.core_product({(2*CW){1'b0}}),.norm_x(nx),.norm_y(ny),.R());
  pipeline_kernel #(.WIDTH(CW),.REGION(REGION),.OUTPUT_FRAC(CF)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x({1'b0,nx}),.y({1'b0,ny}),.out_valid(v3),.product(p3));
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   finish(.A(ad[2]),.B(bd[2]),.core_product(p3),.norm_x(),.norm_y(),.R(packed_result));
 end else if(FORMAT==5) begin : normalized
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x({1'b0,aa}),.y({1'b0,bb}),.out_valid(v3),.product(p3));
  assign packed_result=p3;
 end else begin : integer_format
  wire [WIDTH-1:0] ma=(FORMAT!=0 && aa[WIDTH-1])?(~aa+1'b1):aa;
  wire [WIDTH-1:0] mb=(FORMAT!=0 && bb[WIDTH-1])?(~bb+1'b1):bb;
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION),.RAW(1)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x(ma),.y(mb),.out_valid(v3),.product(p3));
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
  else begin
   out_valid<=0;
   if(ce) begin out_valid<=v3;R<=packed_result;end
  end
 end
 initial begin
  if(FORMAT<0 || FORMAT>5 || (FORMAT==3 && WIDTH!=8) || (FORMAT==4 && WIDTH!=32))
   $fatal(1,"Invalid pipeline format/width");
  if(FORMAT==2 && (DEC_POINT_POS<0 || DEC_POINT_POS>=2*WIDTH))
   $fatal(1,"Invalid fixed-point fractional width");
 end
endmodule
