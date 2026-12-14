`timescale 1ns/1ps
module fp32_add_tb;
 reg [31:0] a,b;wire [31:0] r;
 mac_fp32_add dut(a,b,r);
 integer fi,fo,n;reg [4095:0] input_path,output_path;
 initial begin
  if(!$value$plusargs("INPUT=%s",input_path) || !$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"Missing paths");
  fi=$fopen(input_path,"r");fo=$fopen(output_path,"w");
  if(!fi || !fo) $fatal(1,"Cannot open files");
  while(!$feof(fi)) begin
   n=$fscanf(fi,"%h %h\n",a,b);if(n!=2) $fatal(1,"Bad input");
   #1;$fwrite(fo,"%h\n",r);
  end
  $finish;
 end
endmodule
