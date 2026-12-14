// Signed Q(WIDTH-DEC_POINT_POS).DEC_POINT_POS -> 2*WIDTH bits,
// retaining DEC_POINT_POS fractional bits. One final round-to-nearest-even.
module fixed_point_mul #(parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul #(.WIDTH(WIDTH)) core(ma,mb,magnitude);
 wire [2*WIDTH-1:0] rounded;
 generate if(DEC_POINT_POS==0) begin
  assign rounded=magnitude;
 end else begin
  wire sticky;
  if(DEC_POINT_POS>1) assign sticky=|magnitude[DEC_POINT_POS-2:0];
  else assign sticky=0;
  wire inc=magnitude[DEC_POINT_POS-1] && (sticky || magnitude[DEC_POINT_POS]);
  assign rounded=(magnitude >> DEC_POINT_POS)+inc;
 end endgenerate
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~rounded+1'b1) : rounded;
endmodule
