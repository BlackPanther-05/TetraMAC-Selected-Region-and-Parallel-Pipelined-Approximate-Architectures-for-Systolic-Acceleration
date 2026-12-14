`timescale 1ns / 1ps

//==============================================================
// FP8 E4M3 Approximate Multiplier Testbench — Level 0
// Exhaustive sweep of all 256 x 256 = 65,536 FP8 input pairs
// Golden reference: exact 4-bit x 4-bit mantissa multiply
// Output: CSV + VCD for error analysis and power estimation
//==============================================================

module tb_fp8_e4m3;

    // ---- DUT signals ----
    reg  [7:0] a, b;
    wire [7:0] result_approx;   // Approximate (DUT)
    wire [7:0] result_golden;   // Golden reference

    // ---- Instantiate DUT (approx_t-based FP8 multiplier) ----
    fp8_e4m3_mul dut(
        .A(a), .B(b),
           // Level 0: f0 only
        .R(result_approx)
    );

    // ---- Instantiate golden reference ----
    fp8_e4m3_golden_mul golden(
        .A(a), .B(b),
        .R(result_golden)
    );

    // ---- FP8 E4M3 to real conversion ----
    // Format: [7] sign, [6:3] exponent (bias=7), [2:0] mantissa
    function real fp8_e4m3_to_real;
        input [7:0] fp8;
        reg         sign;
        reg  [3:0]  exponent;
        reg  [2:0]  mantissa;
        real        fraction;
        integer     exp_val;
        begin
            sign     = fp8[7];
            exponent = fp8[6:3];
            mantissa = fp8[2:0];

            // NaN: exp=1111, mantissa=111
            if (exponent == 4'hF && mantissa == 3'b111) begin
                fp8_e4m3_to_real = 0.0;  // Treat NaN as 0 for error calc
            end
            // Zero or subnormal
            else if (exponent == 4'd0) begin
                // Subnormal: (-1)^s * 2^(-6) * (0.mantissa)
                fraction = $itor(mantissa) / 8.0;
                fp8_e4m3_to_real = (sign ? -1.0 : 1.0) * fraction * (2.0 ** (-6));
            end
            // Normal
            else begin
                fraction = 1.0 + ($itor(mantissa) / 8.0);
                exp_val  = $itor(exponent) - 7;
                fp8_e4m3_to_real = (sign ? -1.0 : 1.0) * fraction * (2.0 ** exp_val);
            end
        end
    endfunction

    // ---- Simulation variables ----
    integer i, j;
    integer file_ptr;
    integer test_count;
    real    real_a, real_b, real_golden, real_approx;
    real    error_bias, relative_error;

    // ---- Main simulation ----
    initial begin

        file_ptr = $fopen("Simulation_Results/proposed_2/FP8_E4M3/FP8_E4M3_proposed_2.csv", "w");
        $dumpfile("vcd/proposed_2/FP8_E4M3/FP8_E4M3_proposed_2.vcd");
        $dumpvars(0);

        if (file_ptr == 0) begin
            $display("Error: Could not open CSV file.");
            $finish;
        end

        // Header
        $display("----------------------------------------------------------------------------------------------------------------------------");
        $display("| Test |   A_FP8  |   B_FP8  |     Acc_Result     |   Approx_Result  |   Error Bias   |   Relative Error  |");
        $display("----------------------------------------------------------------------------------------------------------------------------");

        $fdisplay(file_ptr, "Test,A,B,Acc_Result,Approx_Result,Error_Bias,Relative_Error");

        test_count = 1;

        // Exhaustive sweep: all 256 x 256 = 65,536 FP8 pairs
        for (i = 0; i < 256; i = i + 1) begin
            a = i[7:0];
            for (j = 0; j < 256; j = j + 1) begin
                b = j[7:0];
                #1;  // Allow combinational logic to settle

                real_a      = fp8_e4m3_to_real(a);
                real_b      = fp8_e4m3_to_real(b);
                real_golden = fp8_e4m3_to_real(result_golden);
                real_approx = fp8_e4m3_to_real(result_approx);

                error_bias = real_golden - real_approx;

                if (real_golden != 0.0)
                    relative_error = error_bias / real_golden;
                else
                    relative_error = 0.0;

                $display("| %5d |  %8b |  %8b |  %14.6f  |  %14.6f  |  %12.6f  |  %12.6f  |",
                         test_count, a, b, real_golden, real_approx, error_bias, relative_error);
                $fdisplay(file_ptr, "%d,%f,%f,%f,%f,%f,%f",
                         test_count, real_a, real_b, real_golden, real_approx, error_bias, relative_error);

                test_count = test_count + 1;
            end
        end

        $fclose(file_ptr);
        $dumpflush;
        #1;
        $dumpoff;

        $display("============================================================");
        $display(" FP8 E4M3 Level 0 DONE. Total tests: %0d", test_count - 1);
        $display("============================================================");
        $finish;
    end

endmodule


//==============================================================
// Golden Reference: Exact FP8 E4M3 Multiplier
// Uses Verilog * operator for exact mantissa product
//==============================================================
module fp8_e4m3_golden_mul(
    input  [7:0] A,
    input  [7:0] B,
    output [7:0] R
);

    wire        sign_a = A[7];
    wire        sign_b = B[7];
    wire        sign_r = sign_a ^ sign_b;

    wire [3:0]  exp_a = A[6:3];
    wire [3:0]  exp_b = B[6:3];

    wire [2:0]  mantissa_a = A[2:0];
    wire [2:0]  mantissa_b = B[2:0];

    // Special cases
    wire a_is_zero = (exp_a == 4'd0) && (mantissa_a == 3'd0);
    wire b_is_zero = (exp_b == 4'd0) && (mantissa_b == 3'd0);
    wire a_is_nan  = (exp_a == 4'hF) && (mantissa_a == 3'b111);
    wire b_is_nan  = (exp_b == 4'hF) && (mantissa_b == 3'b111);

    // Exact mantissa multiplication with hidden bit
    wire [3:0] op_a = (|exp_a) ? {1'b1, mantissa_a} : {1'b0, mantissa_a};
    wire [3:0] op_b = (|exp_b) ? {1'b1, mantissa_b} : {1'b0, mantissa_b};
    wire [7:0] product = op_a * op_b;  // Exact 4x4 = 8-bit product

    // Normalization
    wire normalised = product[7] ? 1'b1 : 1'b0;
    wire [7:0] product_norm = normalised ? product : product << 1;

    // Round: OR of truncated bits for round-to-nearest
    wire round_bit = |product_norm[3:0];
    wire [2:0] product_mantissa = product_norm[6:4] + {2'b0, (product_norm[3] & round_bit)};

    // Exponent
    wire [5:0] sum_exp = {2'b0, exp_a} + {2'b0, exp_b};
    wire [5:0] exp_result = sum_exp - 6'd7 + {5'b0, normalised};

    // Zero result
    wire zero = (a_is_zero | b_is_zero) ? 1'b1 :
                (product_mantissa == 3'd0 && !normalised) ? 1'b1 : 1'b0;

    // Overflow / underflow
    wire overflow  = (~exp_result[5] && exp_result[4:0] >= 5'd15) && !zero;
    wire underflow = exp_result[5] && !zero;

    assign R = (a_is_nan | b_is_nan) ? 8'b0_1111_111 :
               zero                  ? {sign_r, 7'b0} :
               overflow              ? {sign_r, 4'b1110, 3'b111} :
               underflow             ? {sign_r, 7'b0} :
               {sign_r, exp_result[3:0], product_mantissa};

endmodule
