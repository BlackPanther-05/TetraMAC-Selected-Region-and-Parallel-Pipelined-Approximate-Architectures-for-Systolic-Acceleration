`define DESIGN_MODULE floating_point_mul
`timescale 1ns/1ps
module tb;
 parameter WIDTH=32, NUM_CASES=65536, NUM_RAND=65536, SEED=2026, DYNAMIC_MODE=0;
 localparam COUNT=NUM_CASES;
 parameter real CLOCK_PERIOD_NS=1.0;
 reg clk=0; always #(CLOCK_PERIOD_NS/2.0) clk=~clk;
 reg rst=1;
 reg low_power_mode=1'b0;
 wire [3:0] ready;reg [3:0] active;reg phase_ref=0;reg [3:0] pending=0;
 reg [31:0] a[0:3],b[0:3];
 wire [31:0] r[0:3];
 reg [3:0] iv=0; wire [3:0] ov;
 reg [31:0] ah[0:3][0:3],bh[0:3][0:3];
 reg vh[0:3][0:3];
 reg [31:0] previous_r[0:3];
 integer sent[0:3],received[0:3],ids[0:3][0:3];
 reg [63:0] vectors[0:COUNT-1]; string vector_path;
 reg [31:0] vx[0:COUNT-1],vy[0:COUNT-1];
 reg [63:0] exact;
 integer k,lane,j,index,fd,state,cycles,total;

 floating_point_mul #(.WIDTH(WIDTH)) dut(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),.in_ready0(ready[0]),.in_ready1(ready[1]),.in_ready2(ready[2]),.in_ready3(ready[3]),.A0(a[0]),.B0(b[0]),.R0(r[0]),.in_valid0(iv[0]),.out_valid0(ov[0]),.A1(a[1]),.B1(b[1]),.R1(r[1]),.in_valid1(iv[1]),.out_valid1(ov[1]),.A2(a[2]),.B2(b[2]),.R2(r[2]),.in_valid2(iv[2]),.out_valid2(ov[2]),.A3(a[3]),.B3(b[3]),.R3(r[3]),.in_valid3(iv[3]),.out_valid3(ov[3]));
 initial begin
  if(!$value$plusargs("fp32_vectors=%s",vector_path)) $fatal(1,"Missing FP32 vectors"); $readmemh(vector_path,vectors);
  fd=$fopen("Simulation_Results/four-computation-pipeline-power-high/Floating_point/Floating_point_L0.csv","w");if(!fd) $fatal(1,"Cannot open pipeline results");
  $dumpfile("vcd/four-computation-pipeline-power-high/Floating_point/Floating_point_L0.vcd");$dumpvars(0,tb.dut);
  $fdisplay(fd,"Test,A_bits,B_bits,R_bits,Lane");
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
     index=(sent[lane]+lane*16381)%COUNT;
     a[lane]=vectors[index][63:32];b[lane]=vectors[index][31:0];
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
     $fdisplay(fd,"%0d,%h,%h,%h,%0d",ids[lane][3],ah[lane][3],bh[lane][3],r[lane],lane);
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
