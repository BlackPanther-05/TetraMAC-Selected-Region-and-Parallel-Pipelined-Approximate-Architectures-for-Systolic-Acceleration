// FORMAT 0:uint, 1:signed, 2:fixed, 3:FP8 product/FP32 sum, 4:FP32.
// clear starts a new dot product and includes this token's product.
// LOCAL_ACCUM=0 adds token-aligned external partial sum instead of feedback.
module mac_accumulator #(
 parameter FORMAT=0, PW=16, AW=32, LOCAL_ACCUM=1
)(input clk,rst,valid,clear,last,
 input [PW-1:0] product,input [AW-1:0] partial_sum,
 output reg [AW-1:0] sum,output reg out_valid,done,overflow);
 // Keep clear selection outside the feedback arithmetic path.
 wire [AW-1:0] base=LOCAL_ACCUM?sum:partial_sum;
 wire [AW-1:0] next_sum;
 wire next_overflow;
 generate if(FORMAT>=3) begin : fp
  wire [31:0] p;
  if(FORMAT==3) mac_fp8_to_fp32 widen(product,p);
  else assign p=product;
  wire [31:0] accumulated;
  mac_fp32_add add(base,p,accumulated);
  // Equivalent to +0 + p: canonicalize NaN and turn either zero into +0.
  // All other values (including subnormal and infinity) pass unchanged.
  wire [31:0] first_product=(p[30:23]==255 && |p[22:0]) ? 32'h7fc00000 :
                             ((p[30:0]==0) ? 32'b0 : p);
  assign next_sum=clear?first_product:accumulated;
  assign next_overflow=!clear && (next_sum[30:23]==255 && next_sum[22:0]==0 &&
    base[30:23]!=255 && p[30:23]!=255);
 end else begin : integer_sum
  wire [AW-1:0] p;
  if(FORMAT==0) assign p={{(AW-PW){1'b0}},product};
  else assign p={{(AW-PW){product[PW-1]}},product};
  wire [AW:0] extended={1'b0,base}+{1'b0,p};
  assign next_sum=clear?p:extended[AW-1:0];
  if(FORMAT==0) assign next_overflow=!clear && extended[AW];
  else assign next_overflow=!clear && (base[AW-1]==p[AW-1]) && (next_sum[AW-1]!=base[AW-1]);
 end endgenerate
 always @(posedge clk) begin
  if(rst) begin sum<=0;out_valid<=0;done<=0;overflow<=0;end
  else begin
   out_valid<=valid;done<=valid && last;
   if(valid) begin
    sum<=next_sum;
    overflow<=next_overflow | ((LOCAL_ACCUM && !clear)?overflow:1'b0);
   end
  end
 end
 initial begin
  if(FORMAT<0 || FORMAT>4 || AW<PW || (FORMAT>=3 && AW!=32))
   $fatal(1,"Invalid accumulator format/width");
 end
endmodule
