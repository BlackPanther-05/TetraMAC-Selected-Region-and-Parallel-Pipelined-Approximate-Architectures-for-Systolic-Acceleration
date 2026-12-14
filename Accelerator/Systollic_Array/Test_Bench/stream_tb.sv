`timescale 1ns/1ps
module stream_tb;
 parameter FORMAT=0,WIDTH=(FORMAT==4?32:8),SIZE=2,TILE=1,N=SIZE*TILE,LAT=3,CASES=1;
 localparam CTX=FORMAT==4?5:1,CB=CTX>1?$clog2(CTX):1,GROUPS=(CASES+CTX-1)/CTX;
 localparam AW=FORMAT>=3?32:16+$clog2(N), EW=FORMAT>=3?32:24;
 reg clk=0;always #0.5 clk=~clk;
 reg rst=1;
 reg [N*WIDTH-1:0] a=0,b=0;
 reg [N-1:0] av=0,bv=0,first=0,last=0;
 wire [N*N*AW-1:0] result;
 wire [N*N-1:0] valid,overflow;
 wire error;
 reg [N*CB-1:0] context_id=0;wire [N*N*CB-1:0] result_context;
 systolic_stream #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE)) dut(
  .clk(clk),.rst(rst),.west_a(a),.north_b(b),.west_valid(av),.north_valid(bv),
  .west_first(first),.west_last(last),.results(result),.result_valid(valid),
  .overflow(overflow),.alignment_error(error),.west_context(context_id),.result_context(result_context));
 reg [N*N*WIDTH-1:0] ma[0:CASES-1],mb[0:CASES-1];
 reg [N*N*EW-1:0] expected[0:CASES-1];
 reg [N*N-1:0] ov[0:CASES-1];
 reg [4095:0] path,vcd_path;
 integer fd,i,id,got,t,r,c,k,f,age,group,slot,count=0,pass;
 integer updates_seen=0,updates_now=0,peak_updates=0;reg want_update;
 reg want;
 initial begin
  if(!$value$plusargs("INPUT=%s",path)) $fatal(1,"Missing INPUT");
  if($value$plusargs("VCD=%s",vcd_path)) begin $dumpfile(vcd_path);$dumpvars(1,dut);end
  fd=$fopen(path,"r");if(!fd) $fatal(1,"Cannot open INPUT");
  for(i=0;i<CASES;i=i+1) begin
   got=$fscanf(fd,"%h %h %h %h %h\n",id,ma[i],mb[i],expected[i],ov[i]);
   if(got!=5) $fatal(1,"Malformed vector");
  end
  $fclose(fd);
  repeat(2) @(negedge clk);
  // Interrupt a nonempty wave, then verify no old result escapes reset.
  rst=0;av=1;bv=1;first=1;last=1;a=1;b=1;
  @(negedge clk);rst=1;av=0;bv=0;first=0;last=0;
  @(negedge clk);rst=0;
  repeat(3*N+LAT) begin
   @(posedge clk);#0.001;if(valid!==0) $fatal(1,"Aborted token escaped");
   @(negedge clk);
  end
  // Run two batches: fully occupied, then one idle injection cycle per frame.
  for(pass=0;pass<2;pass=pass+1) begin
   for(t=0;t<GROUPS*(N*CTX+pass)+2*N+LAT;t=t+1) begin
    a=0;b=0;av=0;bv=0;first=0;last=0;context_id=0;
    for(r=0;r<N;r=r+1) begin
     age=t-r;
     if(age>=0) begin
      group=age/(N*CTX+pass);slot=age%(N*CTX+pass);
      f=group*CTX+slot%CTX;k=slot/CTX;
      if(f<CASES && k<N) begin
       a[r*WIDTH+:WIDTH]=ma[f][(r*N+k)*WIDTH+:WIDTH];av[r]=1;
       b[r*WIDTH+:WIDTH]=mb[f][(k*N+r)*WIDTH+:WIDTH];bv[r]=1;
       first[r]=(k==0);last[r]=(k==N-1);context_id[r*CB+:CB]=slot%CTX;
      end
     end
    end
    @(posedge clk);#0.001;
    if(error) $fatal(1,"Alignment error t=%0d",t);
    updates_now=0;
    for(r=0;r<N;r=r+1) for(c=0;c<N;c=c+1) begin
`ifndef RETIMED_NETLIST
     age=t-r-c-LAT;want_update=0;
     if(age>=0) begin
      group=age/(N*CTX+pass);slot=age%(N*CTX+pass);
      f=group*CTX+slot%CTX;
      want_update=(slot<N*CTX && f<CASES);
     end
     if(dut.update_valid[r*N+c]!==want_update) $fatal(1,"Update throughput/timing t=%0d PE=%0d,%0d",t,r,c);
     if(want_update) begin updates_seen=updates_seen+1;updates_now=updates_now+1;end
`endif
     age=t-r-c-(N-1)*CTX-LAT;want=0;f=0;
     if(age>=0) begin f=(age/(N*CTX+pass))*CTX+age%(N*CTX+pass);want=(age%(N*CTX+pass)<CTX && f<CASES);end
     if(valid[r*N+c]!==want) $fatal(1,"Stream timing t=%0d PE=%0d,%0d",t,r,c);
     if(want) begin
      if(result_context[(r*N+c)*CB+:CB]!==f%CTX) $fatal(1,"Context mismatch");
      if(result[(r*N+c)*AW+:AW]!==expected[f][(r*N+c)*EW+:AW] || overflow[r*N+c]!==ov[f][r*N+c])
       $fatal(1,"Stream result frame=%0d PE=%0d,%0d",f,r,c);
      count=count+1;
     end
    end
    if(updates_now>peak_updates) peak_updates=updates_now;
    @(negedge clk);
    if(pass==0 && t==8*N*CTX+2*N+LAT) $dumpoff;
   end
  end
`ifndef RETIMED_NETLIST
  if(updates_seen!=2*CASES*N*N*N || peak_updates!=N*N) $fatal(1,"Update count or peak throughput mismatch");
  $display("PASS THROUGHPUT: updates=%0d peak=%0d MAC/cycle",updates_seen,peak_updates);
`endif
  if(count!=2*CASES*N*N) $fatal(1,"Missing results");
  $display("PASS STREAM: %0d frames, contexts=%0d, peak=%0d MAC/cycle",2*CASES,CTX,N*N);
  $finish;
 end
endmodule
