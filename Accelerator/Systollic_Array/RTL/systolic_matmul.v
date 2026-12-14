// One output-stationary square matmul. Boundary injection is row/column skewed.
// SIZE counts MAC tiles. TILE=1 for scalar MACs, TILE=2 for four-lane MACs.
// Compile with the matching MAC_QUAD/MAC_PIPE flags and multiplier directory.
module systolic_matmul #(
 parameter FORMAT=0, WIDTH=(FORMAT==4?32:8), SIZE=2, TILE=1,
 parameter N=SIZE*TILE, MAX_TERMS=256, DEC_POINT_POS=4,
 parameter AW=(FORMAT>=3?32:2*WIDTH+$clog2(MAX_TERMS)),
 parameter CONTEXTS=(FORMAT==4?5:((FORMAT==3 && N>8)?4:1)),CB=(CONTEXTS>1?$clog2(CONTEXTS):1)
)(input clk,rst,start,
 input [N*N*WIDTH-1:0] matrix_a,matrix_b,
 output ready,output reg busy,done,
 output [N*N*AW-1:0] matrix_c,
 output [N*N-1:0] overflow,
 output alignment_error);
 // Matrices are row-major and must remain stable from acceptance through done.
 // Storage/DMA belongs to the surrounding system, not every compute tile.
 localparam TW=$clog2(8*N+32);
 reg [TW-1:0] step;
 reg [N*N-1:0] completed;
 wire [N*N-1:0] cell_done,cell_valid;
 wire [N*WIDTH-1:0] west_a,north_b;
 wire [N-1:0] west_valid,north_valid,west_first,west_last;
 assign ready=!busy && !rst;
 genvar r,c;
 generate for(r=0;r<N;r=r+1) begin : row_injection
  wire active=busy && step>=r && step<r+(N-1)*CONTEXTS+1 && (step-r)%CONTEXTS==0;
  assign west_valid[r]=active;
  assign west_first[r]=active && step==r;
  assign west_last[r]=active && step==r+(N-1)*CONTEXTS;
  localparam IW=(N>1)?$clog2(N):1;
  wire [IW-1:0] index=(step-r)/CONTEXTS;
  wire [N*WIDTH-1:0] row_data=matrix_a[r*N*WIDTH+:N*WIDTH];
  assign west_a[r*WIDTH+:WIDTH]=active ? row_data[index*WIDTH+:WIDTH] : {WIDTH{1'b0}};
 end
 for(c=0;c<N;c=c+1) begin : col_injection
  wire active=busy && step>=c && step<c+(N-1)*CONTEXTS+1 && (step-c)%CONTEXTS==0;
  assign north_valid[c]=active;
  localparam IW=(N>1)?$clog2(N):1;
  wire [IW-1:0] index=(step-c)/CONTEXTS;
  wire [N*WIDTH-1:0] col_data;
  for(genvar k=0;k<N;k=k+1) begin : gather
   assign col_data[k*WIDTH+:WIDTH]=matrix_b[(k*N+c)*WIDTH+:WIDTH];
  end
  assign north_b[c*WIDTH+:WIDTH]=active ? col_data[index*WIDTH+:WIDTH] : {WIDTH{1'b0}};
 end endgenerate
 systolic_mesh #(.FORMAT(FORMAT),.WIDTH(WIDTH),.SIZE(SIZE),.TILE(TILE),
  .MAX_TERMS(MAX_TERMS),.DEC_POINT_POS(DEC_POINT_POS),.AW(AW),.TOKEN_CONTROL(1)) mesh(
  .clk(clk),.rst(rst),.west_a(west_a),.north_b(north_b),
  .west_valid(west_valid),.north_valid(north_valid),.step(step),
  .west_first(west_first),.west_last(west_last),.west_context({(N*CB){1'b0}}),.result_context(),
  .matrix_c(matrix_c),.cell_done(cell_done),.cell_valid(cell_valid),
  .overflow(overflow),.alignment_error(alignment_error));
 always @(posedge clk) begin
  if(rst) begin busy<=0;done<=0;step<=0;completed<=0;end
  else begin
   done<=0;
   if(start && ready) begin busy<=1;step<=0;completed<=0;end
   else if(busy) begin
    if(step<8*N+24) step<=step+1'b1;
    completed<=completed|cell_done;
    if(&(completed|cell_done)) begin busy<=0;done<=1;end
   end
  end
 end
 initial begin
  if(SIZE<1 || (TILE!=1 && TILE!=2) || N>MAX_TERMS)
   $fatal(1,"Invalid systolic dimensions/MAX_TERMS");
 end
endmodule

// Neighbor-connected PE mesh. A moves east and B moves south by one registered
// forwarding hop. Four-lane MACs implement 2x2 spatial blocks, not a reduction.
module systolic_mesh #(
 parameter FORMAT=0,WIDTH=(FORMAT==4?32:8),SIZE=2,TILE=1,N=SIZE*TILE,
 parameter MAX_TERMS=256,DEC_POINT_POS=4,
 parameter AW=(FORMAT>=3?32:2*WIDTH+$clog2(MAX_TERMS)),
 parameter TOKEN_CONTROL=0, TW=$clog2(8*N+32),PW=(FORMAT>=3?WIDTH:2*WIDTH),
 CONTEXTS=(FORMAT==4?5:((FORMAT==3 && N>8)?4:1)),CB=(CONTEXTS>1?$clog2(CONTEXTS):1)
)(input clk,rst,
 input [N*WIDTH-1:0] west_a,north_b,
 input [N-1:0] west_valid,north_valid,input [TW-1:0] step,
 input [N-1:0] west_first,west_last,input [N*CB-1:0] west_context,
 output [N*N*CB-1:0] result_context,
 output [N*N*AW-1:0] matrix_c,output [N*N-1:0] cell_done,cell_valid,overflow,
 output alignment_error);
 wire [WIDTH-1:0] ai[0:N*N-1],bi[0:N*N-1];
 wire [WIDTH-1:0] af[0:N*N-1],bf[0:N*N-1];
 wire [N*N-1:0] av,bv,fv,aligned;
 wire [N*N-1:0] first_tag,last_tag;
 wire [CB-1:0] context_tag[0:N*N-1];
 wire [N*N*PW-1:0] product_debug;
 wire [N*N-1:0] product_valid_debug;
 assign alignment_error=|(av^bv);
 genvar row,col,tr,tc,lane;
 generate for(row=0;row<N;row=row+1) begin : rows
  for(col=0;col<N;col=col+1) begin : cols
   localparam P=row*N+col;
   if(TOKEN_CONTROL) begin : token_tags
    if(col==0) begin
     assign first_tag[P]=west_first[row];assign last_tag[P]=west_last[row];
     assign context_tag[P]=west_context[row*CB+:CB];
    end else begin
     reg first_q,last_q;reg [CB-1:0] context_q;
     always @(posedge clk) begin
      if(rst) begin first_q<=0;last_q<=0;context_q<=0;end
      else begin first_q<=first_tag[P-1]&aligned[P-1];last_q<=last_tag[P-1]&aligned[P-1];context_q<=context_tag[P-1];end
     end
     assign first_tag[P]=first_q;assign last_tag[P]=last_q;assign context_tag[P]=context_q;
    end
   end else begin
    assign context_tag[P]=0;
    assign first_tag[P]=step==row+col;
    assign last_tag[P]=step==row+col+N-1;
   end
   if(col==0) begin
    assign ai[P]=west_a[row*WIDTH+:WIDTH];assign av[P]=west_valid[row];
   end else begin
    assign ai[P]=af[P-1];assign av[P]=fv[P-1];
   end
   if(row==0) begin
    assign bi[P]=north_b[col*WIDTH+:WIDTH];assign bv[P]=north_valid[col];
   end else begin
    assign bi[P]=bf[P-N];assign bv[P]=fv[P-N];
   end
   assign aligned[P]=av[P]&bv[P]&!rst;
  end
 end
 for(tr=0;tr<SIZE;tr=tr+1) begin : tile_rows
  for(tc=0;tc<SIZE;tc=tc+1) begin : tile_cols
   localparam L=TILE*TILE;
   wire [L*WIDTH-1:0] a,b,a_forward,b_forward;
   wire [L-1:0] valid,clear,last,forward_valid,out_valid,done,ov,ready;
   wire [L*AW-1:0] sums;
   wire [L*CB-1:0] contexts,result_contexts;
   wire [L*PW-1:0] products;
   wire [L-1:0] pv;
   for(lane=0;lane<L;lane=lane+1) begin : lanes
    localparam R=tr*TILE+lane/TILE,C=tc*TILE+lane%TILE,P=R*N+C;
    assign a[lane*WIDTH+:WIDTH]=ai[P];assign b[lane*WIDTH+:WIDTH]=bi[P];
    assign valid[lane]=aligned[P];
    assign contexts[lane*CB+:CB]=context_tag[P];
    assign result_context[P*CB+:CB]=result_contexts[lane*CB+:CB];
    // A token with reduction index k reaches (R,C) at step R+C+k.
    assign clear[lane]=aligned[P] && first_tag[P];
    assign last[lane]=aligned[P] && last_tag[P];
    assign af[P]=a_forward[lane*WIDTH+:WIDTH];
    assign bf[P]=b_forward[lane*WIDTH+:WIDTH];assign fv[P]=forward_valid[lane];
    assign matrix_c[P*AW+:AW]=sums[lane*AW+:AW];
    assign cell_valid[P]=out_valid[lane];assign cell_done[P]=done[lane];
    assign overflow[P]=ov[lane];
    assign product_debug[P*PW+:PW]=products[lane*PW+:PW];assign product_valid_debug[P]=pv[lane];
   end
   systolic_pe #(.FORMAT(FORMAT),.WIDTH(WIDTH),.LANES(L),
    .MAX_TERMS(MAX_TERMS),.DEC_POINT_POS(DEC_POINT_POS),.AW(AW),.DOT_TERMS(N)) pe(
    .clk(clk),.rst(rst),.A(a),.B(b),.in_valid(valid),.clear(clear),.last(last),
    .context_id(contexts),.result_context(result_contexts),.sum(sums),
    .out_valid(out_valid),.done(done),.overflow(ov),
    .A_forward(a_forward),.B_forward(b_forward),.forward_valid(forward_valid));
  end
 end endgenerate
endmodule

// Streaming boundary interface. Supply row/column-skewed tokens; first/last
// travel with A. Adjacent frames may be injected N clocks apart. Each PE emits
// its final result with result_valid; the consumer must accept it that cycle.
// No matrix storage, dynamic matrix selectors, or frame-completion barrier.
module systolic_stream #(
 parameter FORMAT=0,WIDTH=(FORMAT==4?32:8),SIZE=2,TILE=1,N=SIZE*TILE,
 MAX_TERMS=N,DEC_POINT_POS=4,AW=(FORMAT>=3?32:2*WIDTH+$clog2(MAX_TERMS)),
 CONTEXTS=(FORMAT==4?5:((FORMAT==3 && N>8)?4:1)),CB=(CONTEXTS>1?$clog2(CONTEXTS):1)
)(input clk,rst,
 input [N*WIDTH-1:0] west_a,north_b,
 input [N-1:0] west_valid,north_valid,west_first,west_last,
 input [N*CB-1:0] west_context,output [N*N*CB-1:0] result_context,
 output [N*N*AW-1:0] results,
 output [N*N-1:0] result_valid,overflow,
 output reg alignment_error);
 wire alignment_now;
 always @(posedge clk) begin
  if(rst) alignment_error<=0;else alignment_error<=alignment_now;
 end
 wire [N*N-1:0] update_valid;
 systolic_mesh #(.FORMAT(FORMAT),.WIDTH(WIDTH),.SIZE(SIZE),.TILE(TILE),
  .MAX_TERMS(MAX_TERMS),.DEC_POINT_POS(DEC_POINT_POS),.AW(AW),.TOKEN_CONTROL(1)) mesh(
  .clk(clk),.rst(rst),.west_a(west_a),.north_b(north_b),
  .west_valid(west_valid),.north_valid(north_valid),.west_first(west_first),
  .west_last(west_last),.west_context(west_context),.result_context(result_context),.step({$clog2(8*N+32){1'b0}}),.matrix_c(results),
  .cell_done(result_valid),.cell_valid(update_valid),.overflow(overflow),
  .alignment_error(alignment_now));
endmodule

// Array-local arithmetic pipeline. The standalone MAC implementation is unchanged.
// FP32 contexts hide feedback latency without regrouping a dot product.
module systolic_pe #(
 parameter FORMAT=0,WIDTH=(FORMAT==4?32:8),LANES=1,MAX_TERMS=256,DEC_POINT_POS=4,
 parameter PW=(FORMAT>=3?WIDTH:2*WIDTH),AW=(FORMAT>=3?32:2*WIDTH+$clog2(MAX_TERMS)),
 parameter DOT_TERMS=8,
 parameter MP=(FORMAT==4 || (FORMAT==3 && DOT_TERMS>8)?4:(FORMAT==3?3:2)),
 AP=(FORMAT==4?5:((FORMAT==3 && DOT_TERMS>8)?4:1)),CONTEXTS=AP,CB=(CONTEXTS>1?$clog2(CONTEXTS):1)
)(input clk,rst,input [LANES-1:0] in_valid,clear,last,
 input [LANES*WIDTH-1:0] A,B,input [LANES*CB-1:0] context_id,
 output [LANES*WIDTH-1:0] A_forward,B_forward,output [LANES-1:0] forward_valid,
 output [LANES*AW-1:0] sum,output [LANES-1:0] out_valid,done,overflow,
 output [LANES*CB-1:0] result_context);
`ifdef MAC_PIPE
 localparam ML=4;
`else
 localparam ML=0;
`endif
 localparam PL=MP+ML+1,SMALL_FP8=(FORMAT==3 && DOT_TERMS<=8),IW=19+$clog2(DOT_TERMS);
 // Reuse the existing neighbor-forwarding registers as local multiplier
 // inputs. Preserve this boundary during generic arithmetic retiming: an
 // external operand must never pass through multiplier logic before a flop.
 systolic_operand_register #(.WIDTH(WIDTH),.LANES(LANES)) operand_stage(
  .clk(clk),.rst(rst),.A(A),.B(B),.in_valid(in_valid),
  .A_q(A_forward),.B_q(B_forward),.valid_q(forward_valid));
 wire [LANES*PW-1:0] products;
 wire [LANES-1:0] pv;
 // Only multiplication and forwarding are used; synthesis removes the unused
 // original accumulators. Their source and standalone behavior are preserved.
 // The multiplier is feed-forward. Array-owned validity resets and delays
 // through the operand stage and all ML+MP stages, suppressing every pre-reset product. Its data
 // pipeline therefore needs no reset; this also removes reset fanout/logic.
 accelerator_mac #(.FORMAT(FORMAT),.WIDTH(WIDTH),.LANES(LANES),
  .MAX_TERMS(MAX_TERMS),.DEC_POINT_POS(DEC_POINT_POS),.AW(AW),.LOCAL_TEP(1)) multiply_only(
  .clk(clk),.rst(1'b0),.A(A_forward),.B(B_forward),.in_valid(forward_valid),.clear({LANES{1'b0}}),
  .last({LANES{1'b0}}),.partial_sum({(LANES*AW){1'b0}}),
  .A_forward(),.B_forward(),.forward_valid(),
  .product_debug(products),.product_valid_debug(pv));
 genvar l;
 generate for(l=0;l<LANES;l=l+1) begin : lane
  reg [PW-1:0] product_pipe[0:MP-1];
  reg [PL-1:0] valid_pipe,clear_pipe,last_pipe;
  reg [CB-1:0] context_pipe[0:PL-1];
  reg [AW-1:0] visible_sum;
  reg visible_overflow;
  reg [AW-1:0] add_pipe[0:AP-1];
  reg [AP-1:0] add_valid,add_last,add_overflow;
  reg [CB-1:0] add_context[0:AP-1];
  reg seen,out_valid_q,done_q;
  reg [CB-1:0] context_q;
  wire visibility_enable;
  integer i;
  wire consume=valid_pipe[PL-1];
  wire [CB-1:0] ctx=context_pipe[PL-1];
  wire feedback_valid=add_valid[AP-1];
  wire writeback,final_last,final_overflow;
  wire [AW-1:0] final_sum;
  wire [CB-1:0] final_context;
  assign sum[l*AW+:AW]=seen?(CONTEXTS==1?final_sum:visible_sum):{AW{1'b0}};
  assign overflow[l]=seen?(CONTEXTS==1?final_overflow:visible_overflow):1'b0;
  assign out_valid[l]=CONTEXTS==1?writeback:out_valid_q;
  assign done[l]=CONTEXTS==1?(writeback && final_last):done_q;
  assign result_context[l*CB+:CB]=CONTEXTS==1?{CB{1'b0}}:context_q;
  // Round-robin feedback: the AP-stage pipeline holds AP independent sums.
  // A non-first token returns exactly AP clocks after its previous update.
  // No duplicate context bank or indexed read/write mux is needed.
  wire [AW-1:0] previous=add_pipe[AP-1];
  wire previous_overflow=add_overflow[AP-1];
`ifndef SYNTHESIS
  always @(posedge clk) if(!rst && consume) begin
   if(ctx>=CONTEXTS) $fatal(1,"Invalid systolic context ID");
   if(CONTEXTS>1 && !clear_pipe[PL-1] && (!feedback_valid || add_context[AP-1]!=ctx))
    $fatal(1,"Dot-product updates must follow the fixed context slots");
  end
`endif
  wire [AW-1:0] base=consume?previous:{AW{1'b0}};
  wire [PW-1:0] product=consume?product_pipe[MP-1]:{PW{1'b0}};
  wire [AW-1:0] next_sum;
  wire exception;
  if(SMALL_FP8) begin : exact_fp8_sum
   // Every finite E4M3FN product is an integer multiple of 2^-9 and is
   // bounded by 448. For <=8 terms, all partial sums fit 21 magnitude bits,
   // so binary32 addition is exact. Accumulate these units plus a NaN flag.
   wire [IW-1:0] magnitude=product[6:3]==0 ? product[2:0] :
       ({{(IW-4){1'b0}},1'b1,product[2:0]} << (product[6:3]-1'b1));
   wire [IW-1:0] signed_product=product[7]?(~magnitude+1'b1):magnitude;
   wire nan=(product[6:0]==7'h7f) || (!clear_pipe[PL-1] && base[31]);
   wire [IW-1:0] integer_sum=(clear_pipe[PL-1]?{IW{1'b0}}:base[IW-1:0])+signed_product;
   assign next_sum={nan,{(31-IW){1'b0}},integer_sum};
   assign exception=1'b0;
  end else if(FORMAT>=3) begin : floating
   wire [31:0] p,added;
   if(FORMAT==3) mac_fp8_to_fp32 widen(product,p);
   else assign p=product;
   mac_fp32_add add(base,p,added);
   wire [31:0] first_product=(p[30:23]==255 && |p[22:0])?32'h7fc00000:
                              ((p[30:0]==0)?32'b0:p);
   assign next_sum=clear_pipe[PL-1]?first_product:added;
   assign exception=!clear_pipe[PL-1] && next_sum[30:23]==255 &&
     next_sum[22:0]==0 && base[30:23]!=255 && p[30:23]!=255;
  end else begin : integer_sum
   wire [AW-1:0] p;
   if(FORMAT==0) assign p={{(AW-PW){1'b0}},product};
   else assign p={{(AW-PW){product[PW-1]}},product};
   wire [AW:0] extended={1'b0,base}+{1'b0,p};
   assign next_sum=clear_pipe[PL-1]?p:extended[AW-1:0];
   if(FORMAT==0) assign exception=!clear_pipe[PL-1] && extended[AW];
   else assign exception=!clear_pipe[PL-1] && base[AW-1]==p[AW-1] && next_sum[AW-1]!=base[AW-1];
  end
  // Data pipelines have no reset: validity masks aborted/uninitialized data.
  // Single-context feedback holds through bubbles; rotating contexts follow
  // fixed slots. Zero isolation quiets inactive arithmetic cones.
  // ORFS retimes these stages into the arithmetic; validate retimed netlists.
  always @(posedge clk) begin
   product_pipe[0]<=pv[l]?products[l*PW+:PW]:{PW{1'b0}};
   for(i=1;i<MP;i=i+1) product_pipe[i]<=product_pipe[i-1];
   if(CONTEXTS>1 || consume) add_pipe[0]<=next_sum;
   for(i=1;i<AP;i=i+1) add_pipe[i]<=add_pipe[i-1];
   clear_pipe<={clear_pipe[PL-2:0],in_valid[l] && clear[l]};
   last_pipe<={last_pipe[PL-2:0],in_valid[l] && last[l]};
   context_pipe[0]<=context_id[l*CB+:CB];
   for(i=1;i<PL;i=i+1) context_pipe[i]<=context_pipe[i-1];
   add_last[0]<=last_pipe[PL-1];
   if(CONTEXTS>1 || consume)
    add_overflow[0]<=consume && (exception | (!clear_pipe[PL-1] && previous_overflow));
   add_context[0]<=ctx;
   for(i=1;i<AP;i=i+1) begin
    add_last[i]<=add_last[i-1];add_overflow[i]<=add_overflow[i-1];
    add_context[i]<=add_context[i-1];
   end
  end
  if(SMALL_FP8) begin : fp8_output
   // Exact scaled-integer feedback accepts consecutive FP8 updates. Two
   // independent format stages convert output without slowing that feedback.
   function [31:0] pack_units;
    input [31:0] state;
    reg [IW-1:0] magnitude;
    reg [31:0] normalized;
    reg [4:0] zeros;
    reg [7:0] exponent;
    begin
     magnitude=state[IW-1]?(~state[IW-1:0]+1'b1):state[IW-1:0];
     normalized={{(32-IW){1'b0}},magnitude};zeros=0;
     if(normalized[31:16]==0) begin zeros=zeros+16;normalized=normalized<<16;end
     if(normalized[31:24]==0) begin zeros=zeros+8;normalized=normalized<<8;end
     if(normalized[31:28]==0) begin zeros=zeros+4;normalized=normalized<<4;end
     if(normalized[31:30]==0) begin zeros=zeros+2;normalized=normalized<<2;end
     if(normalized[31]==0) begin zeros=zeros+1;normalized=normalized<<1;end
     exponent=8'd149-zeros;
     if(state[31]) pack_units=32'h7fc00000;
     else if(magnitude==0) pack_units=0;
     else pack_units={state[IW-1],exponent,normalized[30:8]};
    end
   endfunction
   reg [31:0] packed0,packed1;
   reg [1:0] valid_format,last_format;
   reg [CB-1:0] context0,context1;
   always @(posedge clk) begin
    packed0<=pack_units(add_pipe[AP-1]);
    if(valid_format[0]) packed1<=packed0;
    last_format<={last_format[0],add_last[AP-1]};
    context0<=add_context[AP-1];context1<=context0;
   end
   always @(posedge clk) begin
    if(rst) valid_format<=0;
    else valid_format<={valid_format[0],feedback_valid};
   end
   assign writeback=valid_format[1];assign final_sum=packed1;
   assign final_last=last_format[1];assign final_context=context1;
   assign final_overflow=1'b0;
   assign visibility_enable=CONTEXTS==1?valid_format[0]:writeback;
  end else begin : direct_output
   assign writeback=feedback_valid;assign final_sum=add_pipe[AP-1];
   assign final_last=add_last[AP-1];assign final_context=add_context[AP-1];
   assign final_overflow=add_overflow[AP-1];
   assign visibility_enable=CONTEXTS==1?consume:writeback;
  end
  // Rotating FP32 contexts retain one visible copy. Single-context outputs
  // reuse their feedback/format register and infer no duplicate storage.
  always @(posedge clk) if(CONTEXTS>1 && writeback) begin
   visible_sum<=final_sum;visible_overflow<=final_overflow;
  end
  always @(posedge clk) begin
   if(rst) begin
    valid_pipe<=0;add_valid<=0;seen<=0;out_valid_q<=0;done_q<=0;
    context_q<=0;
   end else begin
    valid_pipe<={valid_pipe[PL-2:0],in_valid[l]};
    add_valid[0]<=consume;
    for(i=1;i<AP;i=i+1) add_valid[i]<=add_valid[i-1];
    out_valid_q<=writeback;done_q<=writeback && final_last;
    if(visibility_enable) seen<=1;
    if(writeback) context_q<=final_context;
   end
  end
 end endgenerate
endmodule

// A hard sequential boundary for ABC retiming, shared by local computation
// and neighbor forwarding. The flow flattens it only after retiming finishes.
// Data holds on bubbles; reset only flushes validity, as in the original PE.
(* keep_hierarchy = 1 *)
module systolic_operand_register #(
 parameter WIDTH=8,LANES=1
)(input clk,rst,input [LANES*WIDTH-1:0] A,B,input [LANES-1:0] in_valid,
 output reg [LANES*WIDTH-1:0] A_q,B_q,output reg [LANES-1:0] valid_q);
 genvar lane;
 generate for(lane=0;lane<LANES;lane=lane+1) begin : operands
  always @(posedge clk) if(in_valid[lane]) begin
   A_q[lane*WIDTH+:WIDTH]<=A[lane*WIDTH+:WIDTH];
   B_q[lane*WIDTH+:WIDTH]<=B[lane*WIDTH+:WIDTH];
  end
 end endgenerate
 always @(posedge clk) begin
  if(rst) valid_q<=0;
  else valid_q<=in_valid;
 end
endmodule
