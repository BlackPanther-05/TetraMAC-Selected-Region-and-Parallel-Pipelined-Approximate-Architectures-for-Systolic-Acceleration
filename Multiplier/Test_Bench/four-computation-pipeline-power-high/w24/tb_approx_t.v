`define DESIGN_MODULE approx_t
`timescale 1ns/1ps
module tb_approx_t;
 parameter WIDTH=24, NUM_CASES=65536, NUM_RAND=65536, SEED=2026, DYNAMIC_MODE=0;
 localparam COUNT=((WIDTH==8)?16384:NUM_RAND);
 parameter real CLOCK_PERIOD_NS=1.0;
 reg clk=0; always #(CLOCK_PERIOD_NS/2.0) clk=~clk;
 reg rst=1;
 reg low_power_mode=1'b0;
 wire [3:0] ready;reg [3:0] active;reg phase_ref=0;reg [3:0] pending=0;
 reg [22:0] a[0:3],b[0:3];
 wire [47:0] r[0:3];
 reg [3:0] iv=0; wire [3:0] ov;
 reg [22:0] ah[0:3][0:3],bh[0:3][0:3];
 reg vh[0:3][0:3];
 reg [47:0] previous_r[0:3];
 integer sent[0:3],received[0:3],ids[0:3][0:3];
 reg [63:0] vectors[0:COUNT-1]; string vector_path;
 reg [22:0] vx[0:COUNT-1],vy[0:COUNT-1];
 reg [63:0] exact;
 integer k,lane,j,index,fd,state,cycles,total;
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

 approx_t #(.WIDTH(WIDTH)) dut(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),.in_ready0(ready[0]),.in_ready1(ready[1]),.in_ready2(ready[2]),.in_ready3(ready[3]),.x0(a[0]),.y0(b[0]),.f0(r[0]),.in_valid0(iv[0]),.out_valid0(ov[0]),.x1(a[1]),.y1(b[1]),.f1(r[1]),.in_valid1(iv[1]),.out_valid1(ov[1]),.x2(a[2]),.y2(b[2]),.f2(r[2]),.in_valid2(iv[2]),.out_valid2(ov[2]),.x3(a[3]),.y3(b[3]),.f3(r[3]),.in_valid3(iv[3]),.out_valid3(ov[3]));
 initial begin
  state=SEED;
  for(k=0;k<COUNT;k=k+1) begin
   vx[k]=$random(state);vy[k]=$random(state);
   if(k<121) begin vx[k]=boundary_value(k/11);vy[k]=boundary_value(k%11);end
  end
  fd=$fopen("Simulation_Results/RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/high/results_w24_level0.csv","w");if(!fd) $fatal(1,"Cannot open pipeline results");
  $dumpfile("vcd/four-computation-pipeline-power-high/w24/w24_L0.vcd");$dumpvars(0,tb_approx_t.dut);
  $fdisplay(fd,"level,x_bin,y_bin,f_approx_bin,f_exact_bin,abs_error_bin,Lane");
  for(lane=0;lane<4;lane=lane+1) begin
   a[lane]=0;b[lane]=0;sent[lane]=0;received[lane]=0;
   for(j=0;j<4;j=j+1) begin vh[lane][j]=0;ah[lane][j]=0;bh[lane][j]=0;ids[lane][j]=0;end
  end
  repeat(2) @(negedge clk);rst=0;cycles=0;total=0;
  while(total<4*COUNT) begin
   if(DYNAMIC_MODE) low_power_mode=(cycles/9)%2;
   iv=0;
   for(lane=0;lane<4;lane=lane+1) begin
    // First 32 cycles are fully occupied; later bubbles differ by lane.
    if(sent[lane]<COUNT && (pending[lane] || cycles<32 || (cycles+lane)%17!=0)) begin
     iv[lane]=1;
     index=(sent[lane]+lane*4093)%COUNT;
     a[lane]=vx[index];b[lane]=vy[index];
    end
   end
   for(lane=0;lane<4;lane=lane+1) previous_r[lane]=r[lane];
   @(posedge clk);active=ready;
   if(active !== (low_power_mode?(phase_ref?4'b1100:4'b0011):4'b1111)) $fatal(1,"Wrong vertical pair schedule");
   phase_ref=low_power_mode?~phase_ref:0;
   for(lane=0;lane<4;lane=lane+1) begin
    if(active[lane]) begin
    for(j=3;j>0;j=j-1) begin
     vh[lane][j]=vh[lane][j-1];ah[lane][j]=ah[lane][j-1];bh[lane][j]=bh[lane][j-1];ids[lane][j]=ids[lane][j-1];
    end
    vh[lane][0]=iv[lane];ah[lane][0]=a[lane];bh[lane][0]=b[lane];ids[lane][0]=sent[lane];
    if(iv[lane]) sent[lane]=sent[lane]+1;
    pending[lane]=0;
    end
   end
   for(lane=0;lane<4;lane=lane+1) if(iv[lane] && !active[lane]) pending[lane]=1;
   #(CLOCK_PERIOD_NS/10.0);
   for(lane=0;lane<4;lane=lane+1) begin
    if(!active[lane] && r[lane]!==previous_r[lane]) $fatal(1,"Inactive result register switched");
    if(ov[lane]!==(active[lane] && vh[lane][3])) $fatal(1,"Pipeline valid latency mismatch lane %0d cycle %0d",lane,cycles);
    if(ov[lane]) begin
     if((^r[lane])===1'bx) $fatal(1,"Unknown pipelined output");
     exact=(((64'd1<<(WIDTH-1))+ah[lane][3])*((64'd1<<(WIDTH-1))+bh[lane][3]))>>(WIDTH-1);
     $fdisplay(fd,"0,%b,%b,%b,%048b,%048b,%0d",ah[lane][3],bh[lane][3],r[lane],exact[47:0],(r[lane]>exact)?r[lane]-exact:exact-r[lane],lane);
     received[lane]=received[lane]+1;total=total+1;
    end
   end
   cycles=cycles+1;if(cycles>4*COUNT+64) $fatal(1,"Pipeline failed to drain");
   @(negedge clk);
  end
  for(lane=0;lane<4;lane=lane+1) if(received[lane]!=COUNT) $fatal(1,"Dropped or duplicated products");
  $display("PIPELINE PASS: four-stage latency, back-to-back traffic, independent bubbles, drain; %0d products",total);
  $display("PIPELINE_CLOCK_CYCLES=%0d",cycles+2);
  $fclose(fd);$dumpflush;$finish;
 end
endmodule
