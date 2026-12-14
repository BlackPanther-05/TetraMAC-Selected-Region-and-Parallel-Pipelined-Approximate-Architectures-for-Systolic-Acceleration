// One shared phase bit, no generated/gated fabric clocks. FPGA FF clock enables
// preserve in-flight state. This is dynamic switching control, not rail gating.
module power_mode_control(input clk,rst,low_power_mode,output [3:0] ready);
 reg phase=1'b0; // FPGA INIT also defines a deterministic OOC power-replay phase.
 always @(posedge clk) begin
  if(rst) phase<=0;
  else if(low_power_mode) phase<=~phase;
  else phase<=0;
 end
 assign ready=rst?4'b0000:(!low_power_mode?4'b1111:(phase?4'b1100:4'b0011));
endmodule
