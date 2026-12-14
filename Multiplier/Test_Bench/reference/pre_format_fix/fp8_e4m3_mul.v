//Author: Nipun (extended from Y's FP32 design)
//Date: 2025/07/10
//Description: FP8 E4M3 floating point multiplication using approx_t
//Note:        This module performs FP8 E4M3 FLOATING POINT MULTIPLICATION.
//             Format: 1 sign + 4 exponent + 3 mantissa, bias=7
//             Uses approx_t with WIDTH=8 (3-bit mantissa zero-padded to 7 bits)
//             to enable all 6 approximation levels.

module fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    
    input [5:0] Conf_Bit_Mask,  // 6-bit mask for WIDTH=8 approx_t
    
    output [7:0] R
);
    
    // ---- Sign ----
    wire sign_a, sign_b, sign_r;
    assign sign_a = A[7];
    assign sign_b = B[7];
    assign sign_r = sign_a ^ sign_b;

    // ---- Exponent (4-bit, bias=7) ----
    wire [3:0] exp_a, exp_b;
    assign exp_a = A[6:3];
    assign exp_b = B[6:3];

    // ---- Mantissa (3-bit) ----
    wire [2:0] mantissa_a, mantissa_b;
    assign mantissa_a = A[2:0];
    assign mantissa_b = B[2:0];

    // ---- Special value detection ----
    // E4M3: Zero when exp=0 and mantissa=0
    wire a_is_zero = (exp_a == 4'd0) && (mantissa_a == 3'd0);
    wire b_is_zero = (exp_b == 4'd0) && (mantissa_b == 3'd0);
    // E4M3: NaN when exp=1111 and mantissa=111
    wire a_is_nan  = (exp_a == 4'hF) && (mantissa_a == 3'b111);
    wire b_is_nan  = (exp_b == 4'hF) && (mantissa_b == 3'b111);
    wire either_nan  = a_is_nan | b_is_nan;
    wire either_zero = a_is_zero | b_is_zero;

    // ---- Pad 3-bit mantissa to 7-bit for WIDTH=8 approx_t ----
    // This preserves the [1,2) structure: {1, mantissa, 0000} inside approx_t
    wire [6:0] mantissa_a_padded;
    wire [6:0] mantissa_b_padded;
    assign mantissa_a_padded = {mantissa_a, 4'b0000};
    assign mantissa_b_padded = {mantissa_b, 4'b0000};

    // ---- Approximate mantissa multiplication ----
    wire [15:0] mantissa_out_raw;  // 2*WIDTH=16 bits output

    approx_t #(
        .WIDTH(8)
    ) m_approx_t (
        .x(mantissa_a_padded),
        .y(mantissa_b_padded),
        .Conf_Bit_Mask(Conf_Bit_Mask),
        .f(mantissa_out_raw)
    );

    // ---- Normalization ----
    // For WIDTH=8: bits [8:7] indicate the integer part of the product
    // shift[1]=1 means product >= 2.0, need right-shift and exponent +1
    wire [1:0] shift;
    assign shift = mantissa_out_raw[8:7];

    // Extract 7-bit mantissa, then take top 3 for FP8 E4M3
    wire [6:0] mantissa_full;
    assign mantissa_full = shift[1] ? mantissa_out_raw[7:1] : mantissa_out_raw[6:0];

    // Take top 3 bits as the FP8 mantissa result
    wire [2:0] mantissa_r_raw;
    assign mantissa_r_raw = mantissa_full[6:4];

    // ---- Exponent computation ----
    // exp_r = exp_a + exp_b - bias + normalization
    // Using wider arithmetic to detect overflow/underflow
    // Same structure as FP32 wrapper: exp_a + exp_b + bias_correction
    // For bias=7: correction = -8 + shift (where -8 = ~7 in offset form)
    // shift[1]=1: product>=2, exponent +1; shift[0]&&~shift[1]: product in [1,2)
    wire [5:0] exp_sum;
    assign exp_sum = {2'b0, exp_a} + {2'b0, exp_b} 
                   + {4'b1111, shift[1], shift[0] && ~shift[1]};
    // 4'b1111 in 6-bit context: {4'b1111, x, y} = 6'b1111xy
    // 6'b111100 = 60 = -4 mod 64... 
    // Actually let me compute: for bias=7, we need exp_a+exp_b-7+norm
    // -7 in 6-bit two's complement = 64-7 = 57 = 6'b111001
    // With shift: -7 + shift[1] for normalization
    // Let me use a cleaner formulation:

    wire [5:0] exp_adjusted;
    assign exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, shift[1]};

    // ---- Overflow / Underflow detection ----
    // E4M3: valid exponent range is 1-14 (0=subnormal/zero, 15=NaN)
    wire overflow;
    assign overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow;
    assign underflow = exp_adjusted[5];  // negative exponent sum

    // ---- Final result assembly ----
    wire [2:0] mantissa_r;
    wire [3:0] exp_r;
    
    // Overflow: saturate to max E4M3 value (exp=1110, mantissa=111 = 448)
    assign mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    assign exp_r      = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    // Handle special cases: NaN, zero, normal
    assign R = either_nan  ? 8'b0_1111_111 :    // NaN
               either_zero ? {sign_r, 7'b0} :   // Zero
               {sign_r, exp_r, mantissa_r};      // Normal result

endmodule
