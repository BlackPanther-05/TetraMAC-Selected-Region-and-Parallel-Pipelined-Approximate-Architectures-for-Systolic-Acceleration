// Signed Q(WIDTH-DEC_POINT_POS).DEC_POINT_POS -> 2*WIDTH bits,
// retaining DEC_POINT_POS fractional bits. One final round-to-nearest-even.
module fixed_point_mul_lane #(parameter REGION=0, parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul_lane #(.WIDTH(WIDTH),.REGION(REGION)) core(ma,mb,magnitude);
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

// Independent combinational lanes: no clock, arbiter, or output mux.
module fixed_point_mul #(parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A0,B0,
 
 output signed [2*WIDTH-1:0] R0,
 input signed [WIDTH-1:0] A1,B1,
 
 output signed [2*WIDTH-1:0] R1,
 input signed [WIDTH-1:0] A2,B2,
 
 output signed [2*WIDTH-1:0] R2,
 input signed [WIDTH-1:0] A3,B3,
 
 output signed [2*WIDTH-1:0] R3
);
 fixed_point_mul_lane #(.REGION(0),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane0(.A(A0),.B(B0),.R(R0));
 fixed_point_mul_lane #(.REGION(1),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane1(.A(A1),.B(B1),.R(R1));
 fixed_point_mul_lane #(.REGION(2),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane2(.A(A2),.B(B2),.R(R2));
 fixed_point_mul_lane #(.REGION(3),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
