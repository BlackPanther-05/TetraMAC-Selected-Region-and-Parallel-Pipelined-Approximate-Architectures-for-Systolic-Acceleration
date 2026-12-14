module signed_int_mul_lane #(parameter REGION=0, parameter WIDTH=8)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul_lane #(.WIDTH(WIDTH),.REGION(REGION)) core(ma,mb,magnitude);
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~magnitude+1'b1) : magnitude;
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module signed_int_mul #(parameter WIDTH=8)(
 input signed [WIDTH-1:0] A0,B0,
 
 output signed [2*WIDTH-1:0] R0,
 input signed [WIDTH-1:0] A1,B1,
 
 output signed [2*WIDTH-1:0] R1,
 input signed [WIDTH-1:0] A2,B2,
 
 output signed [2*WIDTH-1:0] R2,
 input signed [WIDTH-1:0] A3,B3,
 
 output signed [2*WIDTH-1:0] R3
);
 signed_int_mul_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.A(A0),.B(B0),.R(R0));
 signed_int_mul_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.A(A1),.B(B1),.R(R1));
 signed_int_mul_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.A(A2),.B(B2),.R(R2));
 signed_int_mul_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
