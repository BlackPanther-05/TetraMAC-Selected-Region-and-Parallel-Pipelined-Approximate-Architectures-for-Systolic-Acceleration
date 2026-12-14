`timescale 1ns/1ps
module tb_approx_t;
 parameter WIDTH=8, NUM_RAND=65536, SEED=2026;
 localparam COUNT=(WIDTH==8)?16384:NUM_RAND;
 reg [WIDTH-2:0] x[0:3],y[0:3];
 wire [2*WIDTH-1:0] f[0:3];
 reg [63:0] exact;
 integer k,lane,index,fd,state;
 approx_t #(.WIDTH(WIDTH)) dut(.x0(x[0]),.y0(y[0]),.f0(f[0]),.x1(x[1]),.y1(y[1]),.f1(f[1]),.x2(x[2]),.y2(y[2]),.f2(f[2]),.x3(x[3]),.y3(y[3]),.f3(f[3]));
 initial begin
  state=SEED;
  fd=$fopen("Simulation_Results/RTL_proposed_Approx_t_Parallel_four_computation/results_w8_level0.csv","w"); if(!fd) $fatal(1,"Cannot open results");
  $dumpfile("vcd/four-computation/core_w8.vcd"); $dumpvars(0,tb_approx_t.dut);
  $fdisplay(fd,"level,x_bin,y_bin,f_approx_bin,f_exact_bin,abs_error_bin,Lane");
  for(k=0;k<COUNT;k=k+1) begin
   for(lane=0;lane<4;lane=lane+1) begin
    index=(k+lane*4093)%COUNT; x[lane]=index>>7; y[lane]=index;
   end
   #1;
   for(lane=0;lane<4;lane=lane+1) begin
    if((^f[lane])===1'bx) $fatal(1,"Unknown output");
    exact=(((64'd1<<(WIDTH-1))+x[lane])*((64'd1<<(WIDTH-1))+y[lane]))>>(WIDTH-1);
    $fdisplay(fd,"0,%b,%b,%b,%016b,%016b,%0d",x[lane],y[lane],f[lane],exact[15:0],(f[lane]>exact)?f[lane]-exact:exact-f[lane],lane);
   end
  end
  $fclose(fd); $dumpflush; $finish;
 end
endmodule
