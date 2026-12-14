// Compile one multiplier directory per build (module names intentionally overlap).
// Define MAC_QUAD for four lanes; MAC_PIPE for the four-stage copied multiplier.
module accelerator_mac #(
 parameter FORMAT=0, WIDTH=(FORMAT==4?32:8), DEC_POINT_POS=4,
 parameter LANES=1, MAX_TERMS=256, LOCAL_ACCUM=1, LOCAL_TEP=0,
 parameter PW=(FORMAT>=3?WIDTH:2*WIDTH),
 parameter AW=(FORMAT>=3?32:2*WIDTH+$clog2(MAX_TERMS))
)(input clk,rst,
 input [LANES-1:0] in_valid,clear,last,
 input [LANES*WIDTH-1:0] A,B,
 input [LANES*AW-1:0] partial_sum,
 output [LANES-1:0] in_ready,
 output [LANES*AW-1:0] sum,
 output [LANES-1:0] out_valid,done,overflow,
 output reg [LANES*WIDTH-1:0] A_forward,B_forward,
 output reg [LANES-1:0] forward_valid,
 // Debug/verification boundary: rounded result of the copied multiplier.
 output [LANES*PW-1:0] product_debug,
 output [LANES-1:0] product_valid_debug);
 assign in_ready={LANES{!rst}};
 wire [LANES-1:0] pv;
 wire [LANES*PW-1:0] products;
 assign product_debug=products;assign product_valid_debug=pv;
 genvar i;
 generate for(i=0;i<LANES;i=i+1) begin : lane
  wire c,l;wire [AW-1:0] ps;
`ifdef MAC_PIPE
  reg [3:0] cp,lp;
  always @(posedge clk) begin
   if(rst) begin cp<=0;lp<=0;end
   else begin cp<={cp[2:0],clear[i]};lp<={lp[2:0],last[i]};end
  end
  assign c=cp[3];assign l=lp[3];
  if(!LOCAL_ACCUM) begin : external_pipeline
   reg [AW-1:0] sp[0:3];integer j;
   always @(posedge clk) begin
    if(rst) for(j=0;j<4;j=j+1) sp[j]<=0;
    else begin sp[0]<=partial_sum[i*AW+:AW];for(j=1;j<4;j=j+1) sp[j]<=sp[j-1];end
   end
   assign ps=sp[3];
  end else assign ps=0;
`else
  assign c=clear[i];assign l=last[i];assign ps=partial_sum[i*AW+:AW];
`endif
  // Isolation avoids activity from invalid products entering the accumulator.
  wire [PW-1:0] active_product=pv[i]?products[i*PW+:PW]:{PW{1'b0}};
  mac_accumulator #(.FORMAT(FORMAT),.PW(PW),.AW(AW),.LOCAL_ACCUM(LOCAL_ACCUM)) acc(
   .clk(clk),.rst(rst),.valid(pv[i] && !rst),.clear(c),.last(l),
   .product(active_product),.partial_sum(ps),.sum(sum[i*AW+:AW]),
   .out_valid(out_valid[i]),.done(done[i]),.overflow(overflow[i]));
  always @(posedge clk) begin
   if(rst) begin A_forward[i*WIDTH+:WIDTH]<=0;B_forward[i*WIDTH+:WIDTH]<=0;forward_valid[i]<=0;end
   else begin
    forward_valid[i]<=in_valid[i];
    if(in_valid[i]) begin A_forward[i*WIDTH+:WIDTH]<=A[i*WIDTH+:WIDTH];B_forward[i*WIDTH+:WIDTH]<=B[i*WIDTH+:WIDTH];end
   end
  end
 end endgenerate
 generate
  if(FORMAT==0) begin : format_0
`ifdef MAC_QUAD
   unsigned_int_mul #(.WIDTH(WIDTH)) mul(
`ifdef MAC_PIPE
    .clk(clk),.rst(rst),
    .in_valid0(in_valid[0] && !rst),.out_valid0(pv[0]),
    .in_valid1(in_valid[1] && !rst),.out_valid1(pv[1]),
    .in_valid2(in_valid[2] && !rst),.out_valid2(pv[2]),
    .in_valid3(in_valid[3] && !rst),.out_valid3(pv[3]),
`endif
    .A0(A[0*WIDTH+:WIDTH]),
    .B0(B[0*WIDTH+:WIDTH]),
    .R0(products[0*PW+:PW]),
    .A1(A[1*WIDTH+:WIDTH]),
    .B1(B[1*WIDTH+:WIDTH]),
    .R1(products[1*PW+:PW]),
    .A2(A[2*WIDTH+:WIDTH]),
    .B2(B[2*WIDTH+:WIDTH]),
    .R2(products[2*PW+:PW]),
    .A3(A[3*WIDTH+:WIDTH]),
    .B3(B[3*WIDTH+:WIDTH]),
    .R3(products[3*PW+:PW]));
`ifndef MAC_PIPE
   assign pv=in_valid & {LANES{!rst}};
`endif
`else
   unsigned_int_mul #(.WIDTH(WIDTH)) mul(.A(A),.B(B),.R(products));
   assign pv=in_valid & {LANES{!rst}};
`endif
  end
  else if(FORMAT==1) begin : format_1
`ifdef MAC_QUAD
   signed_int_mul #(.WIDTH(WIDTH)) mul(
`ifdef MAC_PIPE
    .clk(clk),.rst(rst),
    .in_valid0(in_valid[0] && !rst),.out_valid0(pv[0]),
    .in_valid1(in_valid[1] && !rst),.out_valid1(pv[1]),
    .in_valid2(in_valid[2] && !rst),.out_valid2(pv[2]),
    .in_valid3(in_valid[3] && !rst),.out_valid3(pv[3]),
`endif
    .A0(A[0*WIDTH+:WIDTH]),
    .B0(B[0*WIDTH+:WIDTH]),
    .R0(products[0*PW+:PW]),
    .A1(A[1*WIDTH+:WIDTH]),
    .B1(B[1*WIDTH+:WIDTH]),
    .R1(products[1*PW+:PW]),
    .A2(A[2*WIDTH+:WIDTH]),
    .B2(B[2*WIDTH+:WIDTH]),
    .R2(products[2*PW+:PW]),
    .A3(A[3*WIDTH+:WIDTH]),
    .B3(B[3*WIDTH+:WIDTH]),
    .R3(products[3*PW+:PW]));
`ifndef MAC_PIPE
   assign pv=in_valid & {LANES{!rst}};
`endif
`else
   signed_int_mul #(.WIDTH(WIDTH)) mul(.A(A),.B(B),.R(products));
   assign pv=in_valid & {LANES{!rst}};
`endif
  end
  else if(FORMAT==2) begin : format_2
`ifdef MAC_QUAD
   fixed_point_mul #(.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) mul(
`ifdef MAC_PIPE
    .clk(clk),.rst(rst),
    .in_valid0(in_valid[0] && !rst),.out_valid0(pv[0]),
    .in_valid1(in_valid[1] && !rst),.out_valid1(pv[1]),
    .in_valid2(in_valid[2] && !rst),.out_valid2(pv[2]),
    .in_valid3(in_valid[3] && !rst),.out_valid3(pv[3]),
`endif
    .A0(A[0*WIDTH+:WIDTH]),
    .B0(B[0*WIDTH+:WIDTH]),
    .R0(products[0*PW+:PW]),
    .A1(A[1*WIDTH+:WIDTH]),
    .B1(B[1*WIDTH+:WIDTH]),
    .R1(products[1*PW+:PW]),
    .A2(A[2*WIDTH+:WIDTH]),
    .B2(B[2*WIDTH+:WIDTH]),
    .R2(products[2*PW+:PW]),
    .A3(A[3*WIDTH+:WIDTH]),
    .B3(B[3*WIDTH+:WIDTH]),
    .R3(products[3*PW+:PW]));
`ifndef MAC_PIPE
   assign pv=in_valid & {LANES{!rst}};
`endif
`else
   fixed_point_mul #(.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) mul(.A(A),.B(B),.R(products));
   assign pv=in_valid & {LANES{!rst}};
`endif
  end
  else if(FORMAT==3) begin : format_3
`ifdef MAC_QUAD
   fp8_e4m3_mul mul(
`ifdef MAC_PIPE
    .clk(clk),.rst(rst),
    .in_valid0(in_valid[0] && !rst),.out_valid0(pv[0]),
    .in_valid1(in_valid[1] && !rst),.out_valid1(pv[1]),
    .in_valid2(in_valid[2] && !rst),.out_valid2(pv[2]),
    .in_valid3(in_valid[3] && !rst),.out_valid3(pv[3]),
`endif
    .A0(A[0*WIDTH+:WIDTH]),
    .B0(B[0*WIDTH+:WIDTH]),
    .R0(products[0*PW+:PW]),
    .A1(A[1*WIDTH+:WIDTH]),
    .B1(B[1*WIDTH+:WIDTH]),
    .R1(products[1*PW+:PW]),
    .A2(A[2*WIDTH+:WIDTH]),
    .B2(B[2*WIDTH+:WIDTH]),
    .R2(products[2*PW+:PW]),
    .A3(A[3*WIDTH+:WIDTH]),
    .B3(B[3*WIDTH+:WIDTH]),
    .R3(products[3*PW+:PW]));
`ifndef MAC_PIPE
   assign pv=in_valid & {LANES{!rst}};
`endif
`else
   fp8_e4m3_mul mul(.A(A),.B(B),.R(products));
   assign pv=in_valid & {LANES{!rst}};
`endif
  end
  else if(FORMAT==4) begin : format_4
`ifdef MAC_QUAD
   floating_point_mul
`ifdef MAC_PIPE
    #(.LOCAL_TEP(LOCAL_TEP))
`endif
    mul(
`ifdef MAC_PIPE
    .clk(clk),.rst(rst),
    .in_valid0(in_valid[0] && !rst),.out_valid0(pv[0]),
    .in_valid1(in_valid[1] && !rst),.out_valid1(pv[1]),
    .in_valid2(in_valid[2] && !rst),.out_valid2(pv[2]),
    .in_valid3(in_valid[3] && !rst),.out_valid3(pv[3]),
`endif
    .A0(A[0*WIDTH+:WIDTH]),
    .B0(B[0*WIDTH+:WIDTH]),
    .R0(products[0*PW+:PW]),
    .A1(A[1*WIDTH+:WIDTH]),
    .B1(B[1*WIDTH+:WIDTH]),
    .R1(products[1*PW+:PW]),
    .A2(A[2*WIDTH+:WIDTH]),
    .B2(B[2*WIDTH+:WIDTH]),
    .R2(products[2*PW+:PW]),
    .A3(A[3*WIDTH+:WIDTH]),
    .B3(B[3*WIDTH+:WIDTH]),
    .R3(products[3*PW+:PW]));
`ifndef MAC_PIPE
   assign pv=in_valid & {LANES{!rst}};
`endif
`else
   floating_point_mul mul(.A(A),.B(B),.R(products));
   assign pv=in_valid & {LANES{!rst}};
`endif
  end
 endgenerate
 initial begin
`ifdef MAC_QUAD
  if(LANES!=4) $fatal(1,"Quad build requires LANES=4");
`else
  if(LANES!=1) $fatal(1,"Scalar build requires LANES=1");
`endif
  if(MAX_TERMS<1 || FORMAT<0 || FORMAT>4 || (FORMAT==3 && WIDTH!=8) || (FORMAT==4 && WIDTH!=32))
   $fatal(1,"Invalid MAC parameters");
 end
endmodule
