// WIDTH=8 uses the full-precision four-region identity without normalize/shift-back.
// Larger widths retain fractional core bits through denormalization.
module unsigned_int_mul #(parameter WIDTH=8)(
 input [WIDTH-1:0] A,B,
 
 output [2*WIDTH-1:0] R
);
 generate if(WIDTH==8) begin : exact_small
  approx_t_integer_product #(WIDTH) core(A,B,R);
 end else begin : normalized_large
 localparam POS_BITS=$clog2(WIDTH);
 wire [POS_BITS-1:0] pa,pb;
 leading_one_detector #(WIDTH) la(A,pa),lb(B,pb);
 wire [WIDTH-1:0] na=A << ((WIDTH-1)-pa);
 wire [WIDTH-1:0] nb=B << ((WIDTH-1)-pb);
 wire [2*WIDTH-1:0] product;
 // WIDTH=8 has exact local distances and supports all seven guard bits.
 approx_t_guarded #(.WIDTH(WIDTH),.OUTPUT_FRAC(WIDTH-1)) core(
  .x(na[WIDTH-2:0]),.y(nb[WIDTH-2:0]),.f(product));
 wire [POS_BITS:0] exponent_sum={1'b0,pa}+{1'b0,pb};
 assign R=(|A)&&(|B) ? product >> (2*(WIDTH-1)-exponent_sum) : 0;
 end endgenerate
endmodule
