`timescale 1ns/1ps
module tb_approx_t;
 parameter WIDTH=24, NUM_RAND=65536, SEED=2026;
 localparam COUNT=(WIDTH==8)?16384:NUM_RAND;
 reg [WIDTH-2:0] x[0:3],y[0:3];
 wire [2*WIDTH-1:0] f[0:3];
 reg [63:0] exact;
 reg [WIDTH-2:0] vx[0:COUNT-1],vy[0:COUNT-1];
 integer k,lane,index,fd,state;
    function [WIDTH-2:0] boundary_value;
        input integer index;
        reg [63:0] quarter;
        begin
            quarter = 64'd1 << (WIDTH-3);
            case (index)
                0: boundary_value = 0;
                1: boundary_value = quarter-1;
                2: boundary_value = quarter;
                3: boundary_value = quarter+1;
                4: boundary_value = 2*quarter-1;
                5: boundary_value = 2*quarter;
                6: boundary_value = 2*quarter+1;
                7: boundary_value = 3*quarter-1;
                8: boundary_value = 3*quarter;
                9: boundary_value = 3*quarter+1;
                default: boundary_value = 4*quarter-1;
            endcase
        end
    endfunction
 approx_t #(.WIDTH(WIDTH)) dut(.x0(x[0]),.y0(y[0]),.f0(f[0]),.x1(x[1]),.y1(y[1]),.f1(f[1]),.x2(x[2]),.y2(y[2]),.f2(f[2]),.x3(x[3]),.y3(y[3]),.f3(f[3]));
 initial begin
  state=SEED;
  for(k=0;k<COUNT;k=k+1) begin
   vx[k]=$random(state); vy[k]=$random(state);
   if(k<121) begin vx[k]=boundary_value(k/11); vy[k]=boundary_value(k%11); end
  end
  fd=$fopen("Simulation_Results/RTL_proposed_Approx_t_Parallel_four_computation/results_w24_level0.csv","w"); if(!fd) $fatal(1,"Cannot open results");
  $dumpfile("vcd/four-computation/core_w24.vcd"); $dumpvars(0,tb_approx_t.dut);
  $fdisplay(fd,"level,x_bin,y_bin,f_approx_bin,f_exact_bin,abs_error_bin,Lane");
  for(k=0;k<COUNT;k=k+1) begin
   for(lane=0;lane<4;lane=lane+1) begin
    index=(k+lane*4093)%COUNT; x[lane]=vx[index]; y[lane]=vy[index];
   end
   #1;
   for(lane=0;lane<4;lane=lane+1) begin
    if((^f[lane])===1'bx) $fatal(1,"Unknown output");
    exact=(((64'd1<<(WIDTH-1))+x[lane])*((64'd1<<(WIDTH-1))+y[lane]))>>(WIDTH-1);
    $fdisplay(fd,"0,%b,%b,%b,%048b,%048b,%0d",x[lane],y[lane],f[lane],exact[47:0],(f[lane]>exact)?f[lane]-exact:exact-f[lane],lane);
   end
  end
  $fclose(fd); $dumpflush; $finish;
 end
endmodule
