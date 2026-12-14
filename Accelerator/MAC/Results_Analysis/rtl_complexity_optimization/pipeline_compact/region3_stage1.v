module gold(input [23:0] x,y,output [65:0] probe_bits);localparam WIDTH=24,REGION=3,OUTPUT_FRAC=2,RAW=0;
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=RAW?0:((WIDTH==24)?WIDTH-9+REGION/2:WIDTH-8);
 localparam SY=RAW?0:((WIDTH==24)?WIDTH-9+REGION%2:WIDTH-8);
 localparam QX=RAW?WIDTH:WIDTH-SX, QY=RAW?WIDTH:WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=RAW?((REGION/2?3:1)<<(WIDTH-2)):(AX-4)*(SCALE>>2);
 localparam signed [N-1:0] CY=RAW?((REGION%2?3:1)<<(WIDTH-2)):(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}),ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX,dy=ye-CY;
 wire [N-1:0] mx=dx<0?-dx:dx,my=dy<0?-dy:dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 wire signed [N-1:0] wx=RAW?((REGION%2)?((xe<<1)+xe):xe):((AY==5)?((xe<<2)+xe):((xe<<3)-xe));
 wire signed [N-1:0] wy=RAW?((REGION/2)?((ye<<1)+ye):ye):((AX==5)?((ye<<2)+ye):((ye<<3)-ye));
 wire signed [N-1:0] base=RAW?(((wx+wy)<<(WIDTH-2))-CX*CY):(((wx+wy)<<(WIDTH-3))+OFFSET);

wire [8:0] qa=qx,qb=qy;wire [47:0] bs=$signed(base) >>> 21;assign probe_bits={qa,qb,bs};endmodule
module gate(input [23:0] x,y,output [65:0] probe_bits);localparam WIDTH=24,REGION=3,OUTPUT_FRAC=2,RAW=0;
  localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
  localparam SX=WIDTH-9+REGION/2,SY=WIDTH-9+REGION%2;
  // Retain the full public input range, including bit WIDTH-1.
  localparam QX=WIDTH-SX,QY=WIDTH-SY,RW=32;
  localparam [WIDTH-1:0] CX=(AX-4)*(1<<(WIDTH-3));
  localparam [WIDTH-1:0] CY=(AY-4)*(1<<(WIDTH-3));
  localparam [QX-1:0] KX=CX>>SX;
  localparam [QY-1:0] KY=CY>>SY;
  wire nx=x<CX,ny=y<CY;
  wire [QX-1:0] hx=x[WIDTH-1:SX]-KX;
  wire [QY-1:0] hy=y[WIDTH-1:SY]-KY;
  wire rx=nx?(~x[SX-1] | ~(|x[SX-2:0])):x[SX-1];
  wire ry=ny?(~y[SY-1] | ~(|y[SY-2:0])):y[SY-1];
  wire [QX-1:0] qx=(hx^{QX{nx}})+rx;
  wire [QY-1:0] qy=(hy^{QY{ny}})+ry;
  wire [RW-1:0] xe=x,ye=y;
  wire [RW-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
  wire [RW-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
  localparam [RW-1:0] OFFSET=(4*AX+4*AY-AX*AY)<<(WIDTH-3);
  wire [RW-1:0] base=wx+wy+OFFSET;

wire [8:0] qa=qx,qb=qy;wire [47:0] bs=base;assign probe_bits={qa,qb,bs};endmodule
module proof(input [23:0] x,y,output mismatch);wire [65:0] a,b;gold g(x,y,a);gate n(x,y,b);assign mismatch=|(a^b);endmodule
