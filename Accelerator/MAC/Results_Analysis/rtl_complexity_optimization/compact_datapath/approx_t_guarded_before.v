// Fixed-center Taylor identity with independently quantized signed distances.
// Width 8 uses exact distances. Width 24 keeps the established fine/coarse
// steps for each center. Wide distances make out-of-region inputs well-defined.
module approx_t_guarded #(parameter WIDTH=8, OUTPUT_FRAC=0, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=(WIDTH==24)?(WIDTH-9+REGION/2):(WIDTH-8);
 localparam SY=(WIDTH==24)?(WIDTH-9+REGION%2):(WIDTH-8);
 localparam QX=WIDTH-SX, QY=WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=(AX-4)*(SCALE>>2), CY=(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}), ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX, dy=ye-CY;
 wire [N-1:0] mx=dx<0 ? -dx : dx, my=dy<0 ? -dy : dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 (* use_dsp="no" *) wire [QX+QY-1:0] small_product=qx*qy;
 wire signed [N-1:0] pe=$signed({1'b0,small_product});
 wire signed [N-1:0] magnitude=pe<<(SX+SY);
 wire signed [N-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
 wire signed [N-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
 wire signed [N-1:0] base=((wx+wy)<<(WIDTH-3))+OFFSET;
 wire signed [N-1:0] result=base+((dx[N-1]^dy[N-1]) ? -magnitude : magnitude);
 assign f=result >>> (WIDTH-1-OUTPUT_FRAC);
 initial begin
  if(WIDTH<8 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1 || REGION<0 || REGION>3)
   $fatal(1,"Invalid fixed-region kernel parameters");
 end
endmodule

// Exact raw integer Taylor identity. Centers are 1/4 or 3/4 of the raw range.
module approx_t_integer_product #(parameter WIDTH=8, REGION=0)(
 input [WIDTH-1:0] A,B, output [2*WIDTH-1:0] R
);
 localparam N=2*WIDTH+3;
 localparam signed [N-1:0] CX=(REGION/2 ? 3 : 1)<<(WIDTH-2);
 localparam signed [N-1:0] CY=(REGION%2 ? 3 : 1)<<(WIDTH-2);
 wire signed [WIDTH+1:0] dx=$signed({1'b0,A})-CX,dy=$signed({1'b0,B})-CY;
 (* use_dsp="no" *) wire signed [N-1:0] correction=dx*dy;
 wire signed [N-1:0] ae=$signed({1'b0,A}),be=$signed({1'b0,B});
 wire signed [N-1:0] wx=(REGION%2)?((ae<<1)+ae):ae;
 wire signed [N-1:0] wy=(REGION/2)?((be<<1)+be):be;
 wire signed [N-1:0] result=((wx+wy)<<(WIDTH-2))-CX*CY+correction;
 assign R=result[2*WIDTH-1:0];
endmodule
