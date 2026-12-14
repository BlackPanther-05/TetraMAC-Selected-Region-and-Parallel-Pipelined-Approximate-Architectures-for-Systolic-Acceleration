`timescale 1ns/1ps
module exhaustive_tb;
reg clk=0;always #5 clk=~clk;reg rst=1;
reg [22:0] A,B;
wire [47:0] R;
reg [63:0] ai,bi,start_a,stop_a,domain,start_b,stop_b;
string output_path;
integer fd;
approx_t #(.WIDTH(24)) dut(.x0(23'd0), .y0(23'd0), .x1(23'd0), .y1(23'd0), .x2(A), .y2(B), .f2(R), .x3(23'd0), .y3(23'd0), .clk(clk), .rst(rst), .in_valid0(1'b1), .out_valid0(), .in_valid1(1'b1), .out_valid1(), .in_valid2(1'b1), .out_valid2(), .in_valid3(1'b1), .out_valid3(), .low_power_mode(1'b0), .in_ready0(), .in_ready1(), .in_ready2(), .in_ready3());
initial begin
 repeat(2) @(negedge clk);rst=0;
 if (!$value$plusargs("start=%d",start_a) || !$value$plusargs("stop=%d",stop_a)
 || !$value$plusargs("start_b=%d",start_b) || !$value$plusargs("stop_b=%d",stop_b)
 || !$value$plusargs("domain=%d",domain) || !$value$plusargs("output=%s",output_path))
   $fatal(1,"Missing range/output arguments");
 fd=$fopen(output_path,"w");
 if (!fd) $fatal(1,"Cannot open raw CSV");
 $fdisplay(fd,"A,B,R");
 for(ai=start_a;ai<stop_a;ai=ai+1) begin
  for(bi=start_b;bi<stop_b;bi=bi+1) begin
   @(negedge clk); A=ai; B=bi; repeat(4) @(posedge clk); #1;
   $fdisplay(fd,"%0d,%0d,%h",ai,bi,R);
  end
 end
 $fclose(fd); $finish;
end
endmodule
