`timescale 1ns/1ps
module accelerator_tb;
 parameter FORMAT=0,SIZE=2,TILE=1,N=SIZE*TILE,W=(FORMAT==4?32:8),AW=(FORMAT>=3?32:24);
 localparam UPDATE_LATENCY=(TILE==2?4:0)+(FORMAT==3?6:3);
 localparam EXPECTED_BUSY_CYCLES=3*N-1+UPDATE_LATENCY;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,valid=0;reg [11:0] addr=0;reg [31:0] wd=0;reg [3:0] ws=0;
 wire ready,irq;wire [31:0] rd;
 accelerator_core #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) dut(
 .clk(clk),.rst(rst),.mem_valid(valid),.mem_addr(addr),.mem_wdata(wd),.mem_wstrb(ws),
 .mem_ready(ready),.mem_rdata(rd),.irq(irq));
 task access(input [11:0] address,input [31:0] data,input [3:0] strobe,output [31:0] result);
 integer timeout;
 begin
  @(negedge clk);valid=1;addr=address;wd=data;ws=strobe;timeout=0;
  @(posedge clk);#0.1;
  while(!ready) begin @(posedge clk);#0.1;timeout=timeout+1;if(timeout>10)$fatal(1,"Bus timeout");end
  result=rd;@(negedge clk);valid=0;ws=0;
 end endtask
 task write(input [11:0] address,input [31:0] data);
 reg [31:0] unused;begin access(address,data,15,unused);end endtask
 task read(input [11:0] address,output [31:0] result);
 begin access(address,0,0,result);end endtask
 reg [4095:0] path,vcd;integer fi,got,id,i,tests=0,waited;
 reg [N*N*W-1:0] a,b;reg [N*N*AW-1:0] expected;
 reg [N*N-1:0] ov;reg [31:0] value,expected_word,cycles;
 initial begin
  if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"INPUT required");
  fi=$fopen(path,"r");if(!fi)$fatal(1,"Input open failed");
  if($value$plusargs("VCD=%s",vcd))begin $dumpfile(vcd);$dumpvars(1,dut);end
  repeat(3) @(negedge clk);rst=0;
  read(4,value);if(value!==0 || irq)$fatal(1,"Reset status");
  read('h008,value);
  if(value!==(32'h01000000 | (AW<<16) | (FORMAT<<12) | (TILE<<8) | N))
   $fatal(1,"MMIO INFO compatibility");
  // Check byte-write behavior, invalid/read-only addresses, and W1C errors.
  write('h100,'h12345678);access('h100,'habcdef01,1,value);
  read('h100,value);if(value!==(W==8?32'h01:32'h12345601))$fatal(1,"Byte enables");
  write('h008,0);read('h01c,value);if(value!==1)$fatal(1,"Invalid write error");
  write(0,2);read(4,value);if(value!==0)$fatal(1,"Error clear");
  read('h300,value);read('h01c,value);if(value!==4)$fatal(1,"Premature read");write(0,2);
  access('h101,0,0,value);read('h01c,value);if(value!==1)$fatal(1,"Misalignment");write(0,2);
  // Abort invalidates an in-flight wave; acknowledge and restart must work.
  write(0,1);write(0,4);repeat(12)@(negedge clk);
  read(4,value);if(value!==0)$fatal(1,"Abort leaked completion");
  while(!$feof(fi))begin
   got=$fscanf(fi,"%h %h %h %h %h\n",id,a,b,expected,ov);
   if(got!=5)$fatal(1,"Malformed matrix");
   for(i=0;i<N*N;i=i+1)begin write('h100+4*i,a[i*W+:W]);write('h200+4*i,b[i*W+:W]);end
   write('h00c,id);write('h020,1);write(0,1);
   // Immediate busy write must not alter the frozen operand bank.
   write('h100,~a[W-1:0]);
   waited=0;value=0;
   while(!value[1])begin read(4,value);waited=waited+1;if(waited>100)$fatal(1,"Completion timeout");end
   if(!value[2] || !irq)$fatal(1,"Busy rejection/IRQ");
   read('h01c,value);if(value!==3)$fatal(1,"Busy write code");
   read('h010,value);if(value!==id)$fatal(1,"Task tag");
   read('h014,cycles);if(cycles==0)$fatal(1,"Cycle counter");
   if(FORMAT<4 && cycles!==EXPECTED_BUSY_CYCLES)
    $fatal(1,"Streaming busy cycles got=%0d expected=%0d",cycles,EXPECTED_BUSY_CYCLES);
   read('h018,value);if(value!==tests+1)$fatal(1,"Completion count");
   // Sticky result ownership prevents an unacknowledged restart.
   write(0,1);read('h01c,value);if(value!==2)$fatal(1,"Unacknowledged start");
   for(i=0;i<N*N;i=i+1)begin
    if(FORMAT==1||FORMAT==2) expected_word=$signed(expected[i*AW+:AW]);
    else expected_word=expected[i*AW+:AW];
    read('h300+4*i,value);if(value!==expected_word)$fatal(1,"Result case=%d index=%d got=%h expected=%h",id,i,value,expected_word);
    read('h400+4*i,value);if(value!==ov[i])$fatal(1,"Overflow");
   end
   write(0,2);read(4,value);if(value!==0 || irq)$fatal(1,"Acknowledge");
   tests=tests+1;if(tests==4)$dumpoff;
  end
  // Reset abort and byte strobes on control must not accidentally launch.
  access(0,1,2,value);read(4,value);if(value!==0)$fatal(1,"Control byte mask");
  write(0,1);@(negedge clk);rst=1;repeat(2)@(negedge clk);rst=0;
  repeat(15)@(negedge clk);read(4,value);if(value!==0)$fatal(1,"Reset abort");
  $display("PASS accelerator: %0d matrices",tests);$finish;
 end
 initial begin #200000000; $fatal(1,"Global watchdog");end
endmodule
