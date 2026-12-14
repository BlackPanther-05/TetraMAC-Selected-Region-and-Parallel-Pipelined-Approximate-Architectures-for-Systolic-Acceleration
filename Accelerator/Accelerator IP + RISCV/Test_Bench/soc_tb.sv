`timescale 1ns/1ps
module soc_tb;
 parameter FORMAT=0,SIZE=2,TILE=1;
 reg clk=0;always #0.5 clk=~clk;
 reg resetn=0;wire trap,irq,host_valid,bus_fault;wire [31:0] host_data;
 accelerator_picorv32 #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) dut(
 .clk(clk),.resetn(resetn),.trap(trap),.accelerator_irq(irq),
 .host_valid(host_valid),.host_data(host_data),.bus_fault(bus_fault));
 reg [4095:0] firmware,vcd;integer cycles=0,capture_done=0;
 initial begin
  if(!$value$plusargs("FIRMWARE=%s",firmware))$fatal(1,"Firmware required");
  $readmemh(firmware,dut.ram);
  if($value$plusargs("VCD=%s",vcd))begin $dumpfile(vcd);$dumpvars(1,dut);if(FORMAT<4)$dumpvars(1,dut.accelerator);end
  repeat(5)@(negedge clk);resetn=1;
 end
 always @(posedge clk)begin
  #0.1;
  if(resetn)begin
   cycles=cycles+1;
   if(bus_fault || trap)$fatal(1,"CPU trap/bus fault at %0d",cycles);
   if(host_valid)begin
    if(host_data!==1)$fatal(1,"Firmware failed code=%h",host_data);
    $display("PASS PicoRV32 firmware: %0d cycles",cycles);$finish;
   end
   if(cycles==3000000)$fatal(1,"Firmware watchdog");
   if(FORMAT==4) begin if(cycles==2000)$dumpoff;end
   else if(!capture_done && dut.accelerator.completed_count>=1 && !dut.accelerator.done_sticky) begin
    $dumpoff;capture_done=1;
   end
  end
 end
endmodule
