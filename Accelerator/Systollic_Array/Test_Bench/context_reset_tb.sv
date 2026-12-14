`timescale 1ns/1ps
module context_reset_tb;
 parameter FORMAT=4,SIZE=2,TILE=1,N=SIZE*TILE,WIDTH=(FORMAT==4?32:8),LAT=10;
 localparam C=FORMAT==4?5:1,CB=C>1?$clog2(C):1,AW=32;
 localparam [WIDTH-1:0] ONE=(FORMAT==4?32'h3f800000:8'h38);
 localparam [WIDTH-1:0] NAN_VALUE=(FORMAT==4?32'h7fc00000:8'h7f);
 localparam [WIDTH-1:0] LARGE=(FORMAT==4?32'h7f000000:8'h38);
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1;
 reg [N*WIDTH-1:0] a=0,b=0;
 reg [N-1:0] av=0,bv=0,first=0,last=0;
 reg [N*CB-1:0] contexts=0;
 wire [N*N*AW-1:0] results;
 wire [N*N-1:0] valid,overflow;
 wire [N*N*CB-1:0] result_context;
 wire error;
 systolic_stream #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) dut(
  .clk(clk),.rst(rst),.west_a(a),.north_b(b),.west_valid(av),.north_valid(bv),
  .west_first(first),.west_last(last),.west_context(contexts),
  .results(results),.result_valid(valid),.overflow(overflow),
  .result_context(result_context),.alignment_error(error));
 integer t,r,c,age,slot,k,f,count=0;
 reg want;
 reg [4095:0] vcd;
 task drive;
 input integer cycle;input nonzero;
 integer row,local_age,local_slot,term;
 begin
  a=0;b=0;av=0;bv=0;first=0;last=0;contexts=0;
  for(row=0;row<N;row=row+1) begin
   local_age=cycle-row;
   if(local_age>=0 && (nonzero || local_age<2*N*C)) begin
    local_slot=local_age%(N*C);term=local_slot/C;
    av[row]=1;bv[row]=1;first[row]=(term==0);last[row]=(term==N-1);
    contexts[row*CB+:CB]=local_slot%C;
    a[row*WIDTH+:WIDTH]=nonzero?(((local_age/(N*C)*C+local_slot%C)%2==0)?NAN_VALUE:LARGE):0;
    b[row*WIDTH+:WIDTH]=ONE;
   end
  end
 end endtask
 initial begin
  if($value$plusargs("VCD=%s",vcd)) begin $dumpfile(vcd);$dumpvars(1,dut);end
  repeat(2) @(negedge clk);rst=0;
  // Fill all rotating contexts throughout the mesh, then abort with work in flight.
  for(t=0;t<N*C+2*N+LAT;t=t+1) begin drive(t,1);@(negedge clk);end
  rst=1;drive(-N,0);
  repeat(1) begin
   @(posedge clk);#0.001;
   if(valid!==0 || results!==0 || overflow!==0) $fatal(1,"Reset visibility");
   @(negedge clk);
  end
  rst=0;
  // Start every context with zero products. Old NaN/overflow/nonzero pipeline state must
  // not influence any post-reset result or generate an extra completion.
  for(t=0;t<2*N*C+2*N+LAT;t=t+1) begin
   drive(t,0);@(posedge clk);#0.001;
   if(error) $fatal(1,"Alignment after context reset");
   for(r=0;r<N;r=r+1) for(c=0;c<N;c=c+1) begin
    age=t-r-c-(N-1)*C-LAT;want=0;f=0;
    if(age>=0) begin f=(age/(N*C))*C+age%(N*C);want=(age%(N*C)<C && f<2*C);end
    if(valid[r*N+c]!==want) $fatal(1,"Unexpected post-reset completion");
    if(want) begin
     if(results[(r*N+c)*AW+:AW]!==0 || overflow[r*N+c]!==0 || result_context[(r*N+c)*CB+:CB]!==f%C)
      $fatal(1,"Stale context data after reset");
     count=count+1;
    end
   end
   @(negedge clk);
  end
  if(count!=2*C*N*N) $fatal(1,"Missing post-reset context results");
  $display("PASS CONTEXT RESET: N=%0d, format=%0d, results=%0d",N,FORMAT,count);
  $finish;
 end
endmodule
