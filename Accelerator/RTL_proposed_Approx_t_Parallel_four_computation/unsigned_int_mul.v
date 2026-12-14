// WIDTH=8 uses the full-precision four-region identity without normalize/shift-back.
// Larger widths retain fractional core bits through denormalization.
module unsigned_int_mul_lane #(parameter REGION=0, parameter WIDTH=8)(
 input [WIDTH-1:0] A,B,
 
 output [2*WIDTH-1:0] R
);
 generate if(WIDTH==8) begin : exact_small
  approx_t_integer_product #(.WIDTH(WIDTH),.REGION(REGION)) core(A,B,R);
 end else begin : normalized_large
 localparam POS_BITS=$clog2(WIDTH);
 wire [POS_BITS-1:0] pa,pb;
 leading_one_detector #(WIDTH) la(A,pa),lb(B,pb);
 wire [WIDTH-1:0] na=A << ((WIDTH-1)-pa);
 wire [WIDTH-1:0] nb=B << ((WIDTH-1)-pb);
 wire [2*WIDTH-1:0] product;
 // WIDTH=8 has exact local distances and supports all seven guard bits.
 approx_t_guarded #(.REGION(REGION),.WIDTH(WIDTH),.OUTPUT_FRAC(WIDTH-1)) core(
  .x(na[WIDTH-2:0]),.y(nb[WIDTH-2:0]),.f(product));
 wire [POS_BITS:0] exponent_sum={1'b0,pa}+{1'b0,pb};
 assign R=(|A)&&(|B) ? product >> (2*(WIDTH-1)-exponent_sum) : 0;
 end endgenerate
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module unsigned_int_mul #(parameter WIDTH=8)(
 input [WIDTH-1:0] A0,B0,
 
 output [2*WIDTH-1:0] R0,
 input [WIDTH-1:0] A1,B1,
 
 output [2*WIDTH-1:0] R1,
 input [WIDTH-1:0] A2,B2,
 
 output [2*WIDTH-1:0] R2,
 input [WIDTH-1:0] A3,B3,
 
 output [2*WIDTH-1:0] R3
);
 unsigned_int_mul_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.A(A0),.B(B0),.R(R0));
 unsigned_int_mul_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.A(A1),.B(B1),.R(R1));
 unsigned_int_mul_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.A(A2),.B(B2),.R(R2));
 unsigned_int_mul_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
