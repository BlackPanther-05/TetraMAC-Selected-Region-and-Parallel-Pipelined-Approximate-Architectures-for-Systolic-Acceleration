
module ampps_fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    input [5:0] Conf_Bit_Mask,
    output [7:0] R
);
    wire sign_r = A[7] ^ B[7];
    wire [3:0] exp_a = A[6:3];
    wire [3:0] exp_b = B[6:3];
    wire [2:0] man_a = A[2:0];
    wire [2:0] man_b = B[2:0];
    wire a_zero = (exp_a == 4'd0) && (man_a == 3'd0);
    wire b_zero = (exp_b == 4'd0) && (man_b == 3'd0);
    wire a_nan = (exp_a == 4'hF) && (man_a == 3'b111);
    wire b_nan = (exp_b == 4'hF) && (man_b == 3'b111);
    wire [7:0] op_a = {1'b0, (|exp_a), man_a, 3'b000};
    wire [7:0] op_b = {1'b0, (|exp_b), man_b, 3'b000};
    wire [15:0] product;

    ampps_core #(8) m_core(
        .A(op_a),
        .B(op_b),
        .Conf_Bit_Mask(Conf_Bit_Mask),
        .P(product)
    );

    wire product_ge_2 = product[9];
    wire [6:0] mantissa_full = product_ge_2 ? product[8:2] : product[7:1];
    wire [2:0] mantissa_r_raw = mantissa_full[5:3];
    wire [5:0] exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, product_ge_2};
    wire overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow = exp_adjusted[5];
    wire [2:0] mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    wire [3:0] exp_r = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    assign R = (a_nan | b_nan) ? 8'b0_1111_111 :
               (a_zero | b_zero) ? {sign_r, 7'b0} :
               {sign_r, exp_r, mantissa_r};
endmodule


module pctm_fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    input [5:0] Conf_Bit_Mask,
    output [7:0] R
);
    wire sign_r = A[7] ^ B[7];
    wire [3:0] exp_a = A[6:3];
    wire [3:0] exp_b = B[6:3];
    wire [2:0] man_a = A[2:0];
    wire [2:0] man_b = B[2:0];
    wire a_zero = (exp_a == 4'd0) && (man_a == 3'd0);
    wire b_zero = (exp_b == 4'd0) && (man_b == 3'd0);
    wire a_nan = (exp_a == 4'hF) && (man_a == 3'b111);
    wire b_nan = (exp_b == 4'hF) && (man_b == 3'b111);
    wire [7:0] op_a = {1'b0, (|exp_a), man_a, 3'b000};
    wire [7:0] op_b = {1'b0, (|exp_b), man_b, 3'b000};
    wire [15:0] product;

    pctm_core #(8) m_core(
        .A(op_a),
        .B(op_b),
        .Conf_Bit_Mask(Conf_Bit_Mask),
        .P(product)
    );

    wire product_ge_2 = product[9];
    wire [6:0] mantissa_full = product_ge_2 ? product[8:2] : product[7:1];
    wire [2:0] mantissa_r_raw = mantissa_full[5:3];
    wire [5:0] exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, product_ge_2};
    wire overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow = exp_adjusted[5];
    wire [2:0] mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    wire [3:0] exp_r = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    assign R = (a_nan | b_nan) ? 8'b0_1111_111 :
               (a_zero | b_zero) ? {sign_r, 7'b0} :
               {sign_r, exp_r, mantissa_r};
endmodule


module scaletrim_fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    input [5:0] Conf_Bit_Mask,
    output [7:0] R
);
    wire sign_r = A[7] ^ B[7];
    wire [3:0] exp_a = A[6:3];
    wire [3:0] exp_b = B[6:3];
    wire [2:0] man_a = A[2:0];
    wire [2:0] man_b = B[2:0];
    wire a_zero = (exp_a == 4'd0) && (man_a == 3'd0);
    wire b_zero = (exp_b == 4'd0) && (man_b == 3'd0);
    wire a_nan = (exp_a == 4'hF) && (man_a == 3'b111);
    wire b_nan = (exp_b == 4'hF) && (man_b == 3'b111);
    wire [7:0] op_a = {1'b0, (|exp_a), man_a, 3'b000};
    wire [7:0] op_b = {1'b0, (|exp_b), man_b, 3'b000};
    wire [15:0] product;

    scaletrim_core #(8) m_core(
        .A(op_a),
        .B(op_b),
        .Conf_Bit_Mask(Conf_Bit_Mask),
        .P(product)
    );

    wire product_ge_2 = product[9];
    wire [6:0] mantissa_full = product_ge_2 ? product[8:2] : product[7:1];
    wire [2:0] mantissa_r_raw = mantissa_full[5:3];
    wire [5:0] exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, product_ge_2};
    wire overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow = exp_adjusted[5];
    wire [2:0] mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    wire [3:0] exp_r = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    assign R = (a_nan | b_nan) ? 8'b0_1111_111 :
               (a_zero | b_zero) ? {sign_r, 7'b0} :
               {sign_r, exp_r, mantissa_r};
endmodule


module opact_fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    input [5:0] Conf_Bit_Mask,
    output [7:0] R
);
    wire sign_r = A[7] ^ B[7];
    wire [3:0] exp_a = A[6:3];
    wire [3:0] exp_b = B[6:3];
    wire [2:0] man_a = A[2:0];
    wire [2:0] man_b = B[2:0];
    wire a_zero = (exp_a == 4'd0) && (man_a == 3'd0);
    wire b_zero = (exp_b == 4'd0) && (man_b == 3'd0);
    wire a_nan = (exp_a == 4'hF) && (man_a == 3'b111);
    wire b_nan = (exp_b == 4'hF) && (man_b == 3'b111);
    wire [7:0] op_a = {1'b0, (|exp_a), man_a, 3'b000};
    wire [7:0] op_b = {1'b0, (|exp_b), man_b, 3'b000};
    wire [15:0] product;

    opact_mul_core #(8) m_core(
        .A(op_a),
        .B(op_b),
        .Conf_Bit_Mask(Conf_Bit_Mask),
        .P(product)
    );

    wire product_ge_2 = product[9];
    wire [6:0] mantissa_full = product_ge_2 ? product[8:2] : product[7:1];
    wire [2:0] mantissa_r_raw = mantissa_full[5:3];
    wire [5:0] exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, product_ge_2};
    wire overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow = exp_adjusted[5];
    wire [2:0] mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    wire [3:0] exp_r = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    assign R = (a_nan | b_nan) ? 8'b0_1111_111 :
               (a_zero | b_zero) ? {sign_r, 7'b0} :
               {sign_r, exp_r, mantissa_r};
endmodule
