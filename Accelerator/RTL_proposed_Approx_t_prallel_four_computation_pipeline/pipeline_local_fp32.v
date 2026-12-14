// Three arithmetic stages, followed by pipeline_lane's existing format packer.
// Inputs are fractional encodings of normalized significands (S=2^23).
// Centers and quantizer steps are selected independently for every operand.
module pipeline_local_fp32(input clk,rst,in_valid,
 input [22:0] x,y, output reg out_valid, output [47:0] product);
 wire rx=x[22],ry=y[22];
 // Within either half-domain, bit 21 identifies the side of the local TEP.
 wire nx=~x[21],ny=~y[21];
 // Complement + guard/sticky increment rounds magnitude without a wide abs.
 wire fx=nx?(~x[14] | ~(|x[13:0])):x[14];
 wire fy=ny?(~y[14] | ~(|y[13:0])):y[14];
 wire gx=nx?(~x[15] | ~(|x[14:0])):x[15];
 wire gy=ny?(~y[15] | ~(|y[14:0])):y[15];
 wire [6:0] fine_x={1'b0,(x[20:15]^{6{nx}})}+fx;
 wire [6:0] fine_y={1'b0,(y[20:15]^{6{ny}})}+fy;
 wire [5:0] coarse_x={1'b0,(x[20:16]^{5{nx}})}+gx;
 wire [5:0] coarse_y={1'b0,(y[20:16]^{5{ny}})}+gy;
 wire [6:0] qx=rx?{coarse_x,1'b0}:fine_x;
 wire [6:0] qy=ry?{coarse_y,1'b0}:fine_y;
 wire [27:0] xe={5'b0,x},ye={5'b0,y};
 wire [27:0] wx=ry?((xe<<3)-xe):((xe<<2)+xe);
 wire [27:0] wy=rx?((ye<<3)-ye):((ye<<2)+ye);
 // Base is 4*S*T_r; constants are exact at this scale.
 wire [27:0] offset=(!rx && !ry)?28'h1e00000:
                       (rx && ry)?28'h0e00000:28'h1a00000;
 reg [6:0] qx1,qy1;
 reg [27:0] base1,base2;
 reg sub1,sub2,v1,v2;
 reg [12:0] p2;
 reg [27:0] result3;
 // Only q=64 uses bit 6 and its low field is zero. The terms are exclusive.
 (* use_dsp="no" *) wire [11:0] low_product=qx1[5:0]*qy1[5:0];
 wire [12:0] multiply={1'b0,low_product} |
                         (qx1[6]?{qy1,6'b0}:13'b0) |
                         (qy1[6]?{1'b0,qx1[5:0],6'b0}:13'b0);
 wire [27:0] magnitude={6'b0,p2,9'b0};
 wire [27:0] correction=magnitude^{28{sub2}};
 wire [27:0] carry_in={27'b0,sub2};
 wire [27:0] cs=base2^correction^carry_in;
 wire [27:0] cc=((base2&correction)|(base2&carry_in)|(correction&carry_in))<<1;
 always @(posedge clk) begin
  if(rst) begin
   v1<=0;v2<=0;out_valid<=0;qx1<=0;qy1<=0;
   base1<=0;base2<=0;sub1<=0;sub2<=0;p2<=0;result3<=0;
  end else begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   if(in_valid) begin qx1<=qx;qy1<=qy;base1<=wx+wy+offset;sub1<=nx^ny;end
   if(v1) begin p2<=multiply;base2<=base1;sub2<=sub1;end
   if(v2) result3<=cs+cc;
  end
 end
 assign product={20'b0,result3};
endmodule
