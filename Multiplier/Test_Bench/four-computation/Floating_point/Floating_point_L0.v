`define DESIGN_MODULE floating_point_mul
`timescale 1ns/1ps
// All four lanes are driven simultaneously, with distinct operand sequences.
module tb;
 parameter NUM_CASES=65536;
 reg [31:0] a[0:3],b[0:3];
 wire [31:0] r[0:3];
 reg [63:0] vectors [0:NUM_CASES-1]; string vector_path;
 integer k,lane,index,fd;
 floating_point_mul dut(.A0(a[0]),.B0(b[0]),.R0(r[0]),.A1(a[1]),.B1(b[1]),.R1(r[1]),.A2(a[2]),.B2(b[2]),.R2(r[2]),.A3(a[3]),.B3(b[3]),.R3(r[3]));
 initial begin
  if(!$value$plusargs("fp32_vectors=%s",vector_path)) $fatal(1,"Missing FP32 vectors"); $readmemh(vector_path,vectors);
  fd=$fopen("Simulation_Results/four-computation/Floating_point/Floating_point_L0.csv","w"); if(!fd) $fatal(1,"Cannot open results");
  $dumpfile("vcd/four-computation/Floating_point/Floating_point_L0.vcd"); $dumpvars(0,tb.dut);
  $fdisplay(fd,"Test,A_bits,B_bits,R_bits,Lane");
  for(k=0;k<NUM_CASES;k=k+1) begin
   for(lane=0;lane<4;lane=lane+1) begin
    index=(k+lane*16381)%NUM_CASES; a[lane]=vectors[index][63:32]; b[lane]=vectors[index][31:0];
   end
   #1;
   for(lane=0;lane<4;lane=lane+1) begin
    if((^r[lane])===1'bx) $fatal(1,"Unknown output lane %0d step %0d",lane,k);
    $fdisplay(fd,"%0d,%h,%h,%h,%0d",k,a[lane],b[lane],r[lane],lane);
   end
  end
  $fclose(fd); $dumpflush; $finish;
 end
endmodule
