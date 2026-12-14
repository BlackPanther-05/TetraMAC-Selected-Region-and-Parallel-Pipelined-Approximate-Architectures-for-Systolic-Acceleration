// One MMIO-owned matrix on the completed single-context streaming arrays.
// No result-copy bank: completed PE sums remain visible until the next start.
module accelerator_stream_array #(
 parameter FORMAT=0,SIZE=2,TILE=1,WIDTH=8,N=SIZE*TILE,
 parameter AW=(FORMAT==3?32:24),RW=(FORMAT==3?32:2*WIDTH+$clog2(N)),
 parameter UPDATE_LATENCY=(TILE==2?4:0)+(FORMAT==3?6:3),
 parameter STOP=3*N+UPDATE_LATENCY,TW=$clog2(STOP+2)
)(input clk,rst,start,input [N*N*WIDTH-1:0] matrix_a,matrix_b,
 output ready,output reg busy,done,output [N*N*AW-1:0] matrix_c,
 output [N*N-1:0] overflow,output alignment_error);
 reg [TW-1:0] step;
 reg [N*N-1:0] completed;
 wire [N*WIDTH-1:0] west_a,north_b;
 wire [N-1:0] west_valid,north_valid,first,last;
 wire [N*N*RW-1:0] sums;
 wire [N*N-1:0] result_valid;
 assign ready=!busy && !rst;
 genvar r,c,k,p;
 generate for(r=0;r<N;r=r+1) begin : rows
  localparam IW=N>1?$clog2(N):1;
  wire active=busy && step>=r && step<r+N;
  wire [IW-1:0] index=step-r;
  wire [N*WIDTH-1:0] row_data=matrix_a[r*N*WIDTH+:N*WIDTH];
  assign west_valid[r]=active;
  assign first[r]=active && step==r;
  assign last[r]=active && step==r+N-1;
  assign west_a[r*WIDTH+:WIDTH]=active?row_data[index*WIDTH+:WIDTH]:{WIDTH{1'b0}};
 end
 for(c=0;c<N;c=c+1) begin : columns
  localparam IW=N>1?$clog2(N):1;
  wire active=busy && step>=c && step<c+N;
  wire [IW-1:0] index=step-c;
  wire [N*WIDTH-1:0] column_data;
  for(k=0;k<N;k=k+1) begin : gather
   assign column_data[k*WIDTH+:WIDTH]=matrix_b[(k*N+c)*WIDTH+:WIDTH];
  end
  assign north_valid[c]=active;
  assign north_b[c*WIDTH+:WIDTH]=active?column_data[index*WIDTH+:WIDTH]:{WIDTH{1'b0}};
 end
 for(p=0;p<N*N;p=p+1) begin : result_words
  if(FORMAT==1 || FORMAT==2)
   assign matrix_c[p*AW+:AW]={{(AW-RW){sums[p*RW+RW-1]}},sums[p*RW+:RW]};
  else assign matrix_c[p*AW+:AW]={{(AW-RW){1'b0}},sums[p*RW+:RW]};
 end endgenerate
 systolic_stream #(.FORMAT(FORMAT),.WIDTH(WIDTH),.SIZE(SIZE),.TILE(TILE),
  .MAX_TERMS(N),.AW(RW)) array(
  .clk(clk),.rst(rst),.west_a(west_a),.north_b(north_b),
  .west_valid(west_valid),.north_valid(north_valid),.west_first(first),
  .west_last(last),.west_context({N{1'b0}}),.result_context(),
  .results(sums),.result_valid(result_valid),.overflow(overflow),
  .alignment_error(alignment_error));
 always @(posedge clk) begin
  if(rst) begin step<=0;completed<=0;busy<=0;done<=0;end
  else begin
   done<=0;
   if(start && ready) begin step<=0;completed<=0;busy<=1;end
   else if(busy) begin
    if(step<STOP) step<=step+1'b1;
    completed<=completed|result_valid;
    if(&(completed|result_valid)) begin busy<=0;done<=1;end
   end
  end
 end
 initial begin
  if(FORMAT<0 || FORMAT>3 || WIDTH!=8 || SIZE<1 || (TILE!=1 && TILE!=2) || AW<RW)
   $fatal(1,"Invalid non-FP32 streaming accelerator configuration");
 end
endmodule
