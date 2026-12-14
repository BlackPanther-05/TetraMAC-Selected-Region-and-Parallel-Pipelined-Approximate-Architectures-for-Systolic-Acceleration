// Compact fixed-array accelerator. Native PicoRV32-style single outstanding bus.
// Compile one arithmetic family; FORMAT, SIZE and TILE are elaboration choices.
module accelerator_core #(
 parameter FORMAT=0,SIZE=2,TILE=1,WIDTH=(FORMAT==4?32:8),N=SIZE*TILE,
 parameter AW=(FORMAT>=3?32:24)
)(input clk,rst,input mem_valid,input [11:0] mem_addr,
 input [31:0] mem_wdata,input [3:0] mem_wstrb,
 output reg mem_ready,output reg [31:0] mem_rdata,output irq);
 reg [N*N*WIDTH-1:0] a,b;
 wire [N*N*AW-1:0] c;
 wire [N*N-1:0] overflow;
 reg launch,abort_array,done_sticky,error_sticky,irq_enable;
 reg [31:0] task_tag,completion_tag,cycles,completed_count,error_code;
 wire array_busy,array_done,array_ready,alignment_error;
 // Retain ownership during the one-cycle native done-to-sticky handoff.
 wire busy=array_busy|array_done|launch|abort_array;
 wire abort_request=mem_valid && !mem_ready && mem_addr==0 &&
                    mem_wstrb[0] && mem_wdata[2];
 assign irq=irq_enable&(done_sticky|error_sticky);
 generate if(FORMAT<4) begin : completed_streaming_array
  accelerator_stream_array #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE),.AW(AW)) array(
   .clk(clk),.rst(rst|abort_array),.start(launch),.matrix_a(a),.matrix_b(b),
   .ready(array_ready),.busy(array_busy),.done(array_done),.matrix_c(c),
   .overflow(overflow),.alignment_error(alignment_error));
 end else begin : existing_fp32_array
 systolic_matmul #(.FORMAT(FORMAT),.SIZE(SIZE),.TILE(TILE),.AW(AW)) array(
 .clk(clk),.rst(rst|abort_array),.start(launch),.matrix_a(a),.matrix_b(b),
 .ready(array_ready),.busy(array_busy),.done(array_done),.matrix_c(c),
 .overflow(overflow),.alignment_error(alignment_error));
 end endgenerate
 integer index,j;
 task fail;
 input [31:0] code;
 begin error_sticky<=1;error_code<=code;end
 endtask
 always @(posedge clk) begin
  if(rst) begin
   a<=0;b<=0;mem_ready<=0;mem_rdata<=0;launch<=0;abort_array<=0;
   done_sticky<=0;error_sticky<=0;irq_enable<=0;task_tag<=0;
   completion_tag<=0;cycles<=0;completed_count<=0;error_code<=0;
  end else begin
   mem_ready<=0;launch<=0;abort_array<=0;
   if(array_busy) cycles<=cycles+1'b1;
   if(array_done && !abort_array && !abort_request) begin
    done_sticky<=1;completion_tag<=task_tag;completed_count<=completed_count+1'b1;
   end
   if(alignment_error && array_busy) fail(5);
   // A held request is acknowledged once. Master changes it after ready.
   if(mem_valid && !mem_ready) begin
    mem_ready<=1;mem_rdata<=0;
    if(mem_addr[1:0]!=0) fail(1);
    else if(|mem_wstrb) begin
     if(mem_addr==0) begin
      if(mem_wstrb[0]) begin
       if(mem_wdata[1]) begin
        // Acknowledge old state without erasing a newly arriving completion.
        done_sticky<=array_done && !abort_array;
        error_sticky<=alignment_error && array_busy;
        error_code<=(alignment_error && array_busy)?5:0;
       end
       if(mem_wdata[2]) begin abort_array<=1;done_sticky<=0;end
       else if(mem_wdata[0]) begin
        if(busy || done_sticky) fail(2);
        else begin launch<=1;cycles<=0;end
       end
      end
     end else if(mem_addr==12'h020) begin
      if(mem_wstrb[0]) irq_enable<=mem_wdata[0];
     end else if(mem_addr==12'h00c) begin
      if(busy) fail(3);
      else for(j=0;j<4;j=j+1) if(mem_wstrb[j]) task_tag[j*8+:8]<=mem_wdata[j*8+:8];
     end else if((mem_addr>=12'h100 && mem_addr<12'h100+4*N*N) ||
                 (mem_addr>=12'h200 && mem_addr<12'h200+4*N*N)) begin
      if(busy) fail(3);
      else begin
       index=mem_addr[7:2];
       for(j=0;j<WIDTH/8;j=j+1) if(mem_wstrb[j]) begin
        if(mem_addr[9:8]==1) a[index*WIDTH+j*8+:8]<=mem_wdata[j*8+:8];
        else b[index*WIDTH+j*8+:8]<=mem_wdata[j*8+:8];
       end
      end
     end else fail(1);
    end else begin
     case(mem_addr)
      12'h000:mem_rdata<=0;
      12'h004:mem_rdata<={29'b0,error_sticky,done_sticky,busy};
      12'h008:mem_rdata<=32'h01000000 | (AW<<16) | (FORMAT<<12) | (TILE<<8) | N;
      12'h00c:mem_rdata<=task_tag;
      12'h010:mem_rdata<=completion_tag;
      12'h014:mem_rdata<=cycles;
      12'h018:mem_rdata<=completed_count;
      12'h01c:mem_rdata<=error_code;
      12'h020:mem_rdata<={31'b0,irq_enable};
      default:begin
       index=mem_addr[7:2];
       if(mem_addr>=12'h100 && mem_addr<12'h100+4*N*N) mem_rdata<=a[index*WIDTH+:WIDTH];
       else if(mem_addr>=12'h200 && mem_addr<12'h200+4*N*N) mem_rdata<=b[index*WIDTH+:WIDTH];
       else if(mem_addr>=12'h300 && mem_addr<12'h300+4*N*N) begin
        if(busy || !done_sticky) fail(4);
        else if(FORMAT==1 || FORMAT==2) mem_rdata<=$signed(c[index*AW+:AW]);
        else mem_rdata<=c[index*AW+:AW];
       end else if(mem_addr>=12'h400 && mem_addr<12'h400+4*N*N) begin
        if(busy || !done_sticky) fail(4);
        else mem_rdata<={31'b0,overflow[index]};
       end else fail(1);
      end
     endcase
    end
   end
  end
 end
endmodule
