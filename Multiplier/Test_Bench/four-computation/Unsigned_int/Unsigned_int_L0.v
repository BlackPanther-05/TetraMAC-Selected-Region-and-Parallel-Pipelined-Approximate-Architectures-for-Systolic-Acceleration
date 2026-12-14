`define DESIGN_MODULE unsigned_int_mul
`timescale 1ns/1ps
// All four lanes are driven simultaneously, with distinct operand sequences.
module tb;
 parameter NUM_CASES=65536;
 reg [7:0] a[0:3],b[0:3];
 wire [15:0] r[0:3];
 
 integer k,lane,index,fd;
 unsigned_int_mul dut(.A0(a[0]),.B0(b[0]),.R0(r[0]),.A1(a[1]),.B1(b[1]),.R1(r[1]),.A2(a[2]),.B2(b[2]),.R2(r[2]),.A3(a[3]),.B3(b[3]),.R3(r[3]));
 initial begin
  
  fd=$fopen("Simulation_Results/four-computation/Unsigned_int/Unsigned_int_L0.csv","w"); if(!fd) $fatal(1,"Cannot open results");
  $dumpfile("vcd/four-computation/Unsigned_int/Unsigned_int_L0.vcd"); $dumpvars(0,tb.dut);
  $fdisplay(fd,"Test,A_bits,B_bits,R_bits,Lane");
  for(k=0;k<NUM_CASES;k=k+1) begin
   for(lane=0;lane<4;lane=lane+1) begin
    index=(k+lane*16381)%NUM_CASES; a[lane]=(index>>8); b[lane]=index;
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
