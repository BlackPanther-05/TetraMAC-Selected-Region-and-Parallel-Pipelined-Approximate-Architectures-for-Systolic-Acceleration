`timescale 1ns/1ps
module reference_tb;
 localparam WIDTH=8,PW=16,LAT=0;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,iv=0;reg [WIDTH-1:0] a=0,b=0;
 wire [PW-1:0] p[0:3];wire [3:0] pv;
 fixed_point_mul #(.WIDTH(WIDTH), .DEC_POINT_POS(4)) oracle(.A(a),.B(b),.R(p[0]));
assign p[1]=p[0];assign p[2]=p[0];assign p[3]=p[0];assign pv={4{iv}};
 integer fi,fo,got,sent=0,drain=0,j;integer ids[0:3];
 reg [4095:0] ip,op;
 initial begin
  if(!$value$plusargs("INPUT=%s",ip)||!$value$plusargs("OUTPUT=%s",op)) $fatal(1,"Missing paths");
  fi=$fopen(ip,"r");fo=$fopen(op,"w");if(!fi||!fo) $fatal(1,"Paths");
  for(j=0;j<4;j=j+1) ids[j]=-1;
  repeat(2) @(posedge clk);@(negedge clk);rst=0;
  while(drain<4) begin
   got=$fscanf(fi,"%h %h\n",a,b);
   iv=(got==2);if(!iv) begin a=0;b=0;drain=drain+1;end
   for(j=3;j>0;j=j-1) ids[j]=ids[j-1];ids[0]=iv?sent:-1;
   if(iv) sent=sent+1;
   @(posedge clk);#0.1;
   if(ids[LAT]>=0) begin
    if(pv!==4'b1111) $fatal(1,"Reference valid latency");
    $fwrite(fo,"%h %h %h %h\n",p[0],p[1],p[2],p[3]);
   end
   @(negedge clk);
  end
  $fclose(fi);$fclose(fo);$finish;
 end
endmodule
