// Generic testbench for SOTA FP8 E4M3 multipliers
`timescale 1ns / 1ps

module tb;
    reg  [7:0] A;
    reg  [7:0] B;
    wire [7:0] r;
    integer i, j, test_count, file_ptr;
    string exact_text,approx_text;
    real a_real, b_real, exact_real, approx_real, error_bias, relative_error;

    function real fp8_e4m3_to_real;
        input [7:0] fp8;
        reg sign;
        reg [3:0] exponent;
        reg [2:0] mantissa;
        real fraction;
        integer exp_val;
        begin
            sign = fp8[7];
            exponent = fp8[6:3];
            mantissa = fp8[2:0];
            if (exponent == 4'hF && mantissa == 3'b111) begin
                fp8_e4m3_to_real = 0.0;
            end else if (exponent == 4'd0) begin
                fraction = $itor(mantissa) / 8.0;
                fp8_e4m3_to_real = (sign ? -1.0 : 1.0) * fraction * (2.0 ** (-6));
            end else begin
                fraction = 1.0 + ($itor(mantissa) / 8.0);
                exp_val = $itor(exponent) - 7;
                fp8_e4m3_to_real = (sign ? -1.0 : 1.0) * fraction * (2.0 ** exp_val);
            end
        end
    endfunction

    initial begin
        file_ptr = $fopen(`RESULT_CSV, "w");
        $dumpfile(`VCD_FILE);
        $dumpvars(0, tb);
        if (file_ptr == 0) begin
            $display("Error: could not open CSV file %s", `RESULT_CSV);
            $finish;
        end

        $fdisplay(file_ptr, "Test,A,B,Acc_Result,Approx_Result,Error_Bias,Relative_Error,A_bits,B_bits,R_bits");
        test_count = 0;
        for (i = 0; i < 256; i = i + 1) begin
            for (j = 0; j < 256; j = j + 1) begin
                A = i[7:0];
                B = j[7:0];
                #1;
                a_real = fp8_e4m3_to_real(A);
                b_real = fp8_e4m3_to_real(B);
                exact_real = a_real * b_real;
                approx_real = fp8_e4m3_to_real(r);
                error_bias = approx_real - exact_real;
                relative_error = (exact_real == 0.0) ? 0.0 : error_bias / exact_real;
                test_count = test_count + 1;
                if((A[6:0]==7'h7f)||(B[6:0]==7'h7f)) exact_text="nan";
                else exact_text=$sformatf("%.17e",exact_real);
                if(r[6:0]==7'h7f) approx_text="nan";
                else approx_text=$sformatf("%.17e",approx_real);
                $fdisplay(file_ptr,"%0d,%.17e,%.17e,%s,%s,nan,nan,%h,%h,%h",
                          test_count,a_real,b_real,exact_text,approx_text,A,B,r);
            end
        end

        $fclose(file_ptr);
        $dumpflush;
        #1;
        $finish;
    end

`ifdef DUT_NO_CONFIG_MASK
    `DESIGN_MODULE dut(.A(A), .B(B),  .R(r));
`else
    `DESIGN_MODULE dut(.A(A), .B(B), .Conf_Bit_Mask(`CONF_MASK), .R(r));
`endif
endmodule
