`timescale 1ns/1ps
module mac_tb;
 parameter FORMAT=0, WIDTH=(FORMAT==4?32:8), LANES=1, LOCAL_ACCUM=1;
 localparam PW=(FORMAT>=3?WIDTH:2*WIDTH),AW=(FORMAT>=3?32:24);
 localparam real CLOCK_PERIOD_NS=1.0; // 1 GHz functional stimulus
 reg clk=0;always #(CLOCK_PERIOD_NS/2.0) clk=~clk;
 reg rst=1;reg [LANES-1:0] iv=0,clear=0,last=0;
 reg [LANES*WIDTH-1:0] a=0,b=0;
 reg [LANES*AW-1:0] ps=0;
 wire [LANES*AW-1:0] sum;
 wire [LANES-1:0] ov,done,overflow,ready,pv,fv;
 wire [LANES*PW-1:0] product;
 wire [LANES*WIDTH-1:0] af,bf;
 accelerator_mac #(.FORMAT(FORMAT),.WIDTH(WIDTH),.LANES(LANES),.LOCAL_ACCUM(LOCAL_ACCUM)) dut(
  .clk(clk),.rst(rst),.in_valid(iv),.clear(clear),.last(last),.A(a),.B(b),.partial_sum(ps),
  .sum(sum),.out_valid(ov),.done(done),.overflow(overflow),.in_ready(ready),
  .A_forward(af),.B_forward(bf),.forward_valid(fv),.product_debug(product),.product_valid_debug(pv));
 integer fin,fout,got,cycle=0;reg [4095:0] vcd_path;reg [4095:0] path,output_path;
 initial begin
  if(!$value$plusargs("INPUT=%s",path) || !$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"Missing paths");
  fin=$fopen(path,"r");fout=$fopen(output_path,"w");
  if(!fin || !fout) $fatal(1,"Cannot open vectors/trace");
  if($value$plusargs("VCD=%s",vcd_path)) begin
   $dumpfile(vcd_path);$dumpvars(1,dut);
  end
  repeat(2) @(negedge clk);
  while(!$feof(fin)) begin
   got=$fscanf(fin,"%h %h %h %h %h %h %h\n",rst,iv,clear,last,a,b,ps);
   if(got!=7) $fatal(1,"Invalid vector row");
   @(posedge clk);
   $fwrite(fout,"%h %h ",pv,product);
   #0.001; // sample 1 ps after nonblocking register updates
   $fwrite(fout,"%h %h %h %h %h %h %h %h\n",ov,done,overflow,sum,ready,fv,af,bf);
   cycle=cycle+1;
   @(negedge clk);
  end
  $fclose(fin);$fclose(fout);$finish;
 end
endmodule
