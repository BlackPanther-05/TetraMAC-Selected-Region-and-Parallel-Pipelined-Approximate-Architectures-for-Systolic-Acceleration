module ampps_fixed_point_mul
#(parameter WIDTH = 8,
  parameter DEC_POINT_POS = 4)
(
    input  signed [WIDTH-1:0] A,
    input  signed [WIDTH-1:0] B,
    input  [WIDTH-3:0] Conf_Bit_Mask,
    output signed [2*WIDTH-1:0] R
);
    wire signed [2*WIDTH-1:0] raw_R;
    ampps_signed_int_mul #(WIDTH) m_sint(.A(A), .B(B), .Conf_Bit_Mask(Conf_Bit_Mask), .R(raw_R));
    wire signed [2*WIDTH-1:0] rounded = raw_R + (1 <<< (DEC_POINT_POS - 1));
    assign R = rounded >>> DEC_POINT_POS;
endmodule
