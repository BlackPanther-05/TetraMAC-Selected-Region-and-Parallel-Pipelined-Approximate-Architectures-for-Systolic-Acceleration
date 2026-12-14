// Simulation platform: unmodified CVA6, ideal AXI RAM, uncached 32-bit MMIO.
// Four alternative arithmetic modes share the same CPU build; only one is selected.
// This wrapper is a simulation harness, not a synthesizable SoC/CDC implementation.
module cva6_accelerator_sim #(
 parameter SIZE=8, TILE=1,
 parameter config_pkg::cva6_cfg_t Cfg=build_config_pkg::build_config(cva6_config_pkg::cva6_cfg)
)(input logic clk_i, rst_ni, input logic [1:0] mode_i,
 output logic [31:0] exit_o);
 import ariane_axi::*;
 import "DPI-C" function longint unsigned ram_read(input longint unsigned addr);
 import "DPI-C" function void ram_write(input longint unsigned addr, data, input byte unsigned strb);
 import "DPI-C" function void audit_event(input int kind, mode, value);
 req_t req; resp_t resp;
 cva6 #(.CVA6Cfg(Cfg),.noc_req_t(req_t),.noc_resp_t(resp_t)) cpu (
 .clk_i,.rst_ni,.boot_addr_i(64'h80000000),.hart_id_i(64'b0),
 .irq_i(2'b0),.ipi_i(1'b0),.time_irq_i(1'b0),.debug_req_i(1'b0),
 .rvfi_probes_o(),.cvxif_req_o(),.cvxif_resp_i('0),.noc_req_o(req),.noc_resp_i(resp));
 logic [3:0] acc_ready; logic [31:0] acc_rdata[4];
 logic acc_valid; logic [11:0] acc_addr; logic [31:0] acc_wdata; logic [3:0] acc_wstrb;
 for(genvar f=0;f<4;f++) begin: modes
 accelerator_core #(.FORMAT(f),.SIZE(SIZE),.TILE(TILE)) accel (
 .clk(clk_i),.rst(!rst_ni),.mem_valid(acc_valid && mode_i==f),
 .mem_addr(acc_addr),.mem_wdata(acc_wdata),.mem_wstrb(acc_wstrb),
 .mem_ready(acc_ready[f]),.mem_rdata(acc_rdata[f]),.irq());
 // Observe native compute and MMIO without modifying firmware or bus timing.
 always_ff @(posedge clk_i) if(rst_ni && mode_i==f) begin
  if(accel.launch) audit_event(0,f,0);
  if(accel.array_done) audit_event(1,f,accel.cycles);
  if(accel.array_busy) audit_event(2,f,0);
  if(acc_valid && acc_ready[f]) begin
   if(|acc_wstrb) audit_event(4,f,acc_addr);
   else begin
    audit_event(3,f,acc_addr);
    if(acc_addr==12'h004) audit_event(5,f,acc_rdata[f]);
   end
  end
 end
 end
 logic rd_pending, wr_pending, w_pending;
 ar_chan_t ar; aw_chan_t aw; w_chan_t w;
 logic [7:0] beat;
 logic [63:0] rd_addr;
 logic rd_mmio,wr_mmio;
 assign rd_addr=ar.addr+({56'b0,beat} << ar.size);
 assign rd_mmio=rd_addr[63:12]==52'h40000;
 assign wr_mmio=aw.addr[63:12]==52'h40000;
 // Serialize native MMIO requests; AXI AR/AW/W remain independent.
 always_comb begin
 acc_valid=0;acc_addr=0;acc_wdata=0;acc_wstrb=0;
 if(wr_pending && w_pending && wr_mmio && !resp.b_valid) begin
 acc_valid=1;acc_addr=aw.addr[11:0];
 acc_wdata=aw.addr[2]?w.data[63:32]:w.data[31:0];
 acc_wstrb=aw.addr[2]?w.strb[7:4]:w.strb[3:0];
 end else if(rd_pending && rd_mmio && !resp.r_valid) begin
 acc_valid=1;acc_addr=rd_addr[11:0];
 end
 end
 always_ff @(posedge clk_i) begin
 if(!rst_ni) begin
 resp<='0;rd_pending<=0;wr_pending<=0;w_pending<=0;beat<=0;exit_o<=0;
 ar<='0;aw<='0;w<='0;
 end else begin
 resp.ar_ready<=!rd_pending && !resp.r_valid;
 resp.aw_ready<=!wr_pending && !resp.b_valid;
 resp.w_ready<=!w_pending && !resp.b_valid;
 if(req.ar_valid && resp.ar_ready) begin
 ar<=req.ar;beat<=0;rd_pending<=1;resp.ar_ready<=0;
 end
 if(req.aw_valid && resp.aw_ready) begin aw<=req.aw;wr_pending<=1;resp.aw_ready<=0;end
 if(req.w_valid && resp.w_ready) begin w<=req.w;w_pending<=1;resp.w_ready<=0;end
 if(resp.r_valid && req.r_ready) begin
 resp.r_valid<=0;
 if(resp.r.last) rd_pending<=0; else beat<=beat+1'b1;
 end
 if(rd_pending && !resp.r_valid) begin
 if(!rd_mmio) begin
 resp.r_valid<=1;resp.r.data<=ram_read(rd_addr & ~64'h7);
 resp.r.id<=ar.id;resp.r.resp<=axi_pkg::RESP_OKAY;
 resp.r.last<=beat==ar.len;
 end else if(acc_valid && !(wr_pending && w_pending && wr_mmio) && acc_ready[mode_i]) begin
 resp.r_valid<=1;resp.r.data<=rd_addr[2]?{acc_rdata[mode_i],32'b0}:{32'b0,acc_rdata[mode_i]};
 resp.r.id<=ar.id;resp.r.resp<=axi_pkg::RESP_OKAY;resp.r.last<=1;
 end
 end
 if(resp.b_valid && req.b_ready) resp.b_valid<=0;
 if(wr_pending && w_pending && !resp.b_valid) begin
 if(aw.len!=0 || !w.last || aw.atop!=0) $fatal(1,"Unsupported AXI write transaction");
 if(!wr_mmio || (acc_valid && acc_ready[mode_i])) begin
 if(!wr_mmio) begin
 if(aw.addr==64'h20000000) exit_o<=w.data[31:0];
 else ram_write(aw.addr & ~64'h7,w.data,w.strb);
 end
 resp.b_valid<=1;resp.b.id<=aw.id;resp.b.resp<=axi_pkg::RESP_OKAY;
 wr_pending<=0;w_pending<=0;
 end
 end
 end
 end
endmodule
