// Generic testbench for SOTA fixed-point multipliers (Q4.4)
`timescale 1ns / 1ps

module tb;
    wire signed [15:0] r;
    reg  signed [7:0]  A;
    reg  signed [7:0]  B;
    integer i, j, test_count, file_ptr;
    real a_real, b_real, exact_real, approx_real, error_bias, relative_error;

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
        for (i = -128; i < 128; i = i + 1) begin
            for (j = -128; j < 128; j = j + 1) begin
                A = i[7:0];
                B = j[7:0];
                #1;
                a_real = $itor(i) / 16.0;
                b_real = $itor(j) / 16.0;
                exact_real = a_real * b_real;
                approx_real = $itor($signed(r)) / 16.0;
                error_bias = approx_real - exact_real;
                relative_error = (exact_real == 0.0) ? 0.0 : error_bias / exact_real;
                test_count = test_count + 1;
                $fdisplay(file_ptr, "%0d,%.17e,%.17e,%.17e,%.17e,%.17e,%.17e,%h,%h,%h",
                          test_count, a_real, b_real, exact_real, approx_real, error_bias, relative_error, A, B, r);
            end
        end

        $fclose(file_ptr);
        $dumpflush;
        #1;
        $finish;
    end

`ifdef DUT_NO_CONFIG_MASK
    `DESIGN_MODULE #(.WIDTH(8), .DEC_POINT_POS(4)) dut(.A(A), .B(B), .R(r));
`else
    `DESIGN_MODULE #(.WIDTH(8), .DEC_POINT_POS(4)) dut(.A(A), .B(B), .R(r), .Conf_Bit_Mask(`CONF_MASK));
`endif
endmodule
