`timescale 1ns/1ps
module exhaustive_tb;
reg [6:0] A,B;
wire [15:0] R;
reg [63:0] ai,bi,start_a,stop_a,domain,start_b,stop_b;
string output_path;
integer fd;
approx_t #(.WIDTH(8)) dut(.x0(7'd0), .y0(7'd0), .Conf_Bit_Mask0(6'd1), .x1(7'd0), .y1(7'd0), .Conf_Bit_Mask1(6'd1), .x2(7'd0), .y2(7'd0), .Conf_Bit_Mask2(6'd1), .x3(A), .y3(B), .Conf_Bit_Mask3(6'd1), .f3(R));
initial begin
 if (!$value$plusargs("start=%d",start_a) || !$value$plusargs("stop=%d",stop_a)
 || !$value$plusargs("start_b=%d",start_b) || !$value$plusargs("stop_b=%d",stop_b)
 || !$value$plusargs("domain=%d",domain) || !$value$plusargs("output=%s",output_path))
   $fatal(1,"Missing range/output arguments");
 fd=$fopen(output_path,"w");
 if (!fd) $fatal(1,"Cannot open raw CSV");
 $fdisplay(fd,"A,B,R");
 for(ai=start_a;ai<stop_a;ai=ai+1) begin
  for(bi=start_b;bi<stop_b;bi=bi+1) begin
   A=ai; B=bi; #1;
   $fdisplay(fd,"%0d,%0d,%h",ai,bi,R);
  end
 end
 $fclose(fd); $finish;
end
endmodule
