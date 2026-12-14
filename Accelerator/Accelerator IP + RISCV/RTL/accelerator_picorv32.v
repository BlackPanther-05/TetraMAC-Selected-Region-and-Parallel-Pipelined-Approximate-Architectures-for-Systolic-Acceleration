// RV32I control system. No CPU multiplier/divider, cache, DMA, or crossbar.
// RAM may be preinitialized using a synthesis-supported $readmemh image.
module accelerator_picorv32 #(
 parameter FORMAT=0,SIZE=2,TILE=1,RAM_WORDS=4096,
 parameter FIRMWARE=""
)(input clk,resetn,output trap,output accelerator_irq,
 output reg host_valid,output reg [31:0] host_data,output reg bus_fault);
 wire valid,instr,ready;
 wire [31:0] addr,wdata,rdata;
 wire [3:0] wstrb;
 wire accel_select=(addr[31:12]==20'h40000);
 wire ram_select=(addr<RAM_WORDS*4);
 wire host_select=(addr==32'h20000000);
 wire accelerator_ready;wire [31:0] accelerator_data;
 reg local_ready;reg [31:0] local_data;
 reg [31:0] ram[0:RAM_WORDS-1];integer byte_index;
 initial if(FIRMWARE!="") $readmemh(FIRMWARE,ram);
 assign ready=accel_select?accelerator_ready:local_ready;
 assign rdata=accel_select?accelerator_data:local_data;
 picorv32 #(.ENABLE_COUNTERS(0),.ENABLE_COUNTERS64(0),.ENABLE_PCPI(0),
 .ENABLE_MUL(0),.ENABLE_DIV(0),.ENABLE_IRQ(0),.STACKADDR(RAM_WORDS*4),
 .PROGADDR_RESET(0)) cpu(
 .clk(clk),.resetn(resetn),.trap(trap),.mem_valid(valid),.mem_instr(instr),
 .mem_ready(ready),.mem_addr(addr),.mem_wdata(wdata),.mem_wstrb(wstrb),.mem_rdata(rdata),
 .pcpi_wr(1'b0),.pcpi_rd(32'b0),.pcpi_wait(1'b0),.pcpi_ready(1'b0),.irq(32'b0));
 accelerator_core #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) accelerator(
 .clk(clk),.rst(!resetn),.mem_valid(valid && accel_select),.mem_addr(addr[11:0]),
 .mem_wdata(wdata),.mem_wstrb(wstrb),.mem_ready(accelerator_ready),
 .mem_rdata(accelerator_data),.irq(accelerator_irq));
 always @(posedge clk) begin
  if(!resetn) begin local_ready<=0;local_data<=0;host_valid<=0;host_data<=0;bus_fault<=0;end
  else begin
   local_ready<=0;host_valid<=0;
   if(valid && !accel_select && !local_ready) begin
    local_ready<=1;local_data<=0;
    if(ram_select) begin
     local_data<=ram[addr[31:2]];
     for(byte_index=0;byte_index<4;byte_index=byte_index+1)
      if(wstrb[byte_index]) ram[addr[31:2]][byte_index*8+:8]<=wdata[byte_index*8+:8];
    end else if(host_select) begin
     if(|wstrb) begin host_valid<=1;host_data<=wdata;end
    end else bus_fault<=1;
   end
  end
 end
endmodule
