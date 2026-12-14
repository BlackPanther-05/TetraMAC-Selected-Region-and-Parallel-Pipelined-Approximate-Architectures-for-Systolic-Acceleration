module signed_int_mul #(parameter WIDTH=8)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul #(.WIDTH(WIDTH)) core(ma,mb,magnitude);
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~magnitude+1'b1) : magnitude;
endmodule
