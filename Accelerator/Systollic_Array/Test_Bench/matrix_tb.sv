`timescale 1ns/1ps
module matrix_tb;
 parameter FORMAT=0,WIDTH=(FORMAT==4?32:8),SIZE=2,TILE=1,N=SIZE*TILE,LAT=3;
 localparam CTX=FORMAT==4?5:1,FRAME=2*N+(N-1)*CTX+LAT;
 parameter VCD_CASES=8;
 localparam AW=FORMAT>=3?32:24;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1,start=0;
 reg [N*N*WIDTH-1:0] a=0,b=0;
 wire ready,busy,done,alignment_error;
 wire [N*N*AW-1:0] c;
 wire [N*N-1:0] overflow;
 systolic_matmul #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) dut(
  .clk(clk),.rst(rst),.start(start),.matrix_a(a),.matrix_b(b),
  .ready(ready),.busy(busy),.done(done),.matrix_c(c),.overflow(overflow),.alignment_error(alignment_error));
 integer fin,fout,got,id,cycle,r,col,tests=0;
 reg [N*N*AW-1:0] expected;
 reg [N*N-1:0] expected_overflow,valid_mask,done_mask;
 reg [4095:0] input_path,output_path,vcd_path;
 task tick;
  begin @(posedge clk);#0.1;end
 endtask
 initial begin
  if(!$value$plusargs("INPUT=%s",input_path) || !$value$plusargs("OUTPUT=%s",output_path)) $fatal(1,"Missing paths");
  fin=$fopen(input_path,"r");fout=$fopen(output_path,"w");
  if(!fin || !fout) $fatal(1,"Cannot open test files");
  if($value$plusargs("VCD=%s",vcd_path)) begin $dumpfile(vcd_path);$dumpvars(1,dut);end
  repeat(2) tick();@(negedge clk);rst=0;
  // Abort a wave while operands/results are still in flight.
  start=1;a={N*N*WIDTH{1'b1}};b={N*N*WIDTH{1'b1}};
  tick();@(negedge clk);start=0;
  repeat(2) tick();@(negedge clk);rst=1;tick();
  if(busy || done || c!==0 || dut.cell_valid!==0) $fatal(1,"Reset failed");
  @(negedge clk);rst=0;a=0;b=0;
  repeat(LAT+4) begin tick();if(done || dut.cell_valid!==0 || c!==0) $fatal(1,"Aborted frame escaped");end
  while(!$feof(fin)) begin
   @(negedge clk);
   got=$fscanf(fin,"%h %h %h %h %h\n",id,a,b,expected,expected_overflow);
   if(got!=5) $fatal(1,"Malformed matrix case");
   if(!ready) $fatal(1,"Not ready between frames");
   start=1;tick();
   if(!busy || done) $fatal(1,"Start handshake failed");
   @(negedge clk);start=0;
   for(cycle=1;cycle<=FRAME;cycle=cycle+1) begin
    // Busy starts are ignored; they must not restart the wave or clear state.
    if(cycle==2) start=1;else start=0;
    tick();
    valid_mask=0;done_mask=0;
    for(r=0;r<N;r=r+1) for(col=0;col<N;col=col+1) begin
     valid_mask[r*N+col]=(cycle>=1+r+col+LAT && cycle<=1+r+col+(N-1)*CTX+LAT && (cycle-1-r-col-LAT)%CTX==0);
     done_mask[r*N+col]=(cycle==1+r+col+(N-1)*CTX+LAT);
    end
    if(alignment_error) $fatal(1,"Wave alignment case=%0d cycle=%0d",id,cycle);
    if(dut.cell_valid!==valid_mask || dut.cell_done!==done_mask)
     $fatal(1,"Token timing case=%0d cycle=%0d valid=%h expected=%h done=%h expected=%h",id,cycle,dut.cell_valid,valid_mask,dut.cell_done,done_mask);
    if(done !== (cycle==FRAME)) $fatal(1,"Frame done timing case=%0d cycle=%0d",id,cycle);
    @(negedge clk);
   end
   start=0;
   if(busy || !ready || c!==expected || overflow!==expected_overflow)
    $fatal(1,"Matrix mismatch case=%0d got=%h expected=%h overflow=%h expected=%h",id,c,expected,overflow,expected_overflow);
   $fwrite(fout,"%0d %h %h\n",id,c,overflow);tests=tests+1;
   if(tests==VCD_CASES) $dumpoff;
  end
  tick();if(done) $fatal(1,"done must be a pulse");
  $display("PASS: %0d matrices, N=%0d, tile=%0d, format=%0d",tests,N,TILE,FORMAT);
  $fclose(fin);$fclose(fout);$finish;
 end
endmodule
