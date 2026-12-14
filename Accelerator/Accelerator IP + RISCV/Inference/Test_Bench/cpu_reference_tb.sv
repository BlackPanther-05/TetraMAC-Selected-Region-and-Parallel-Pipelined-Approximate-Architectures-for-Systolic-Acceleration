`timescale 1ns/1ps
module cpu_reference_tb;
 reg clk=0;always #0.5 clk=~clk;
 reg resetn=0;wire trap,valid,instr;wire [31:0] addr,wdata;wire [3:0] wstrb;
 reg ready=0;reg [31:0] rdata=0;reg [31:0] ram[0:4095];
 reg host_valid=0,fault=0;reg [31:0] host_data;integer j,cycles=0;
 picorv32 #(.ENABLE_COUNTERS(0),.ENABLE_COUNTERS64(0),.ENABLE_PCPI(0),
 .ENABLE_MUL(0),.ENABLE_DIV(0),.ENABLE_IRQ(0),.STACKADDR(16384),.PROGADDR_RESET(0)) cpu(
 .clk(clk),.resetn(resetn),.trap(trap),.mem_valid(valid),.mem_instr(instr),
 .mem_ready(ready),.mem_addr(addr),.mem_wdata(wdata),.mem_wstrb(wstrb),.mem_rdata(rdata),
 .pcpi_wr(1'b0),.pcpi_rd(32'b0),.pcpi_wait(1'b0),.pcpi_ready(1'b0),.irq(32'b0));
 reg [4095:0] firmware;
 initial begin
  if(!$value$plusargs("FIRMWARE=%s",firmware))$fatal(1,"Firmware required");
  $readmemh(firmware,ram);repeat(5)@(negedge clk);resetn=1;
 end
 always @(posedge clk)begin
  if(!resetn)begin ready<=0;rdata<=0;host_valid<=0;host_data<=0;fault<=0;end
  else begin
   ready<=0;host_valid<=0;
   if(valid && !ready)begin
    ready<=1;rdata<=0;
    if(addr<16384)begin
     rdata<=ram[addr[31:2]];
     for(j=0;j<4;j=j+1)if(wstrb[j])ram[addr[31:2]][8*j+:8]<=wdata[8*j+:8];
    end else if(addr==32'h20000000)begin if(|wstrb)begin host_valid<=1;host_data<=wdata;end end
    else fault<=1;
   end
  end
 end
 always @(posedge clk)begin
  #0.1;
  if(resetn)begin
   cycles=cycles+1;
   if(trap || fault)$fatal(1,"CPU reference trap/fault");
   if(host_valid)begin
    if(host_data!==1)$fatal(1,"Software arithmetic mismatch code=%h",host_data);
    $display("PASS CPU reference: %0d cycles",cycles);$finish;
   end
   if(cycles>100000000)$fatal(1,"CPU reference watchdog");
  end
 end
endmodule
