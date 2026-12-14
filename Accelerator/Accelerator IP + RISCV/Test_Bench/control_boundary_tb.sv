`timescale 1ns/1ps
// Integration-controller test double: isolates exact done/abort/ack bus races.
// Arithmetic is independently checked by accelerator_tb and soc_tb.
module accelerator_stream_array #(parameter FORMAT=0,SIZE=2,TILE=1,AW=24,N=SIZE*TILE,WIDTH=8)(
 input clk,rst,start,input [N*N*WIDTH-1:0] matrix_a,matrix_b,
 output ready,output reg busy,done,output [N*N*AW-1:0] matrix_c,
 output [N*N-1:0] overflow,output alignment_error);
 reg [2:0] remaining;
 assign ready=!busy&&!rst;assign matrix_c=0;assign overflow=0;assign alignment_error=0;
 always @(posedge clk)begin
  if(rst)begin busy<=0;done<=0;remaining<=0;end
  else begin
   done<=0;
   if(start&&ready)begin busy<=1;remaining<=3;end
   else if(busy)begin remaining<=remaining-1'b1;if(remaining==1)begin busy<=0;done<=1;end end
  end
 end
endmodule
module control_boundary_tb;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,valid=0;reg [11:0]addr=0;reg [31:0]data=0;reg [3:0]strobe=0;
 wire ready,irq;wire [31:0]rdata;
 accelerator_core dut(.clk(clk),.rst(rst),.mem_valid(valid),.mem_addr(addr),.mem_wdata(data),.mem_wstrb(strobe),.mem_ready(ready),.mem_rdata(rdata),.irq(irq));
 task write(input [11:0]a,input [31:0]d);
 begin
  @(negedge clk);valid=1;addr=a;data=d;strobe=15;
  @(posedge clk);#0.1;if(!ready)$fatal(1,"No bus ack");
  @(negedge clk);valid=0;strobe=0;
 end endtask
 task on_done(input [11:0]a,input [31:0]d);
 begin
  while(!dut.array_done)@(negedge clk);
  valid=1;addr=a;data=d;strobe=15;
  @(posedge clk);#0.1;if(!ready)$fatal(1,"No boundary ack");
  @(negedge clk);valid=0;strobe=0;
 end endtask
 initial begin
  repeat(3)@(negedge clk);rst=0;
  write('h00c,9);write(0,1);on_done('h00c,99);
  if(!dut.done_sticky || dut.task_tag!==9 || dut.completion_tag!==9 || dut.error_code!==3)
   $fatal(1,"Completion boundary must lock tag/operands and capture result");
  write(0,2);write(0,1);on_done(0,4);
  repeat(3)@(negedge clk);
  if(dut.done_sticky || dut.completed_count!==1)$fatal(1,"Abort must override same-edge completion");
  write(0,1);on_done(0,2);
  if(!dut.done_sticky || dut.completed_count!==2)$fatal(1,"Ack must not discard new completion");
  write(0,2);write(0,1);on_done(0,1);
  if(!dut.done_sticky || dut.launch || dut.error_code!==2)$fatal(1,"Start in completion gap must be rejected");
  $display("PASS control boundary races");$finish;
 end
 initial begin #500;$fatal(1,"Boundary watchdog");end
endmodule
