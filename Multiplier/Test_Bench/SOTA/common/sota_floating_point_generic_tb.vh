// Common FP32 sample set: corner pairs + stratified/random bit-pattern pairs.
`timescale 1ns/1ps
module tb;
    parameter NUM_CASES = 65536;
    reg [63:0] vectors [0:NUM_CASES-1];
    reg [31:0] A, B;
    wire [31:0] r;
    integer i, file_ptr;
    string vector_path, exact_text, approx_text;
    real a_real, b_real, exact_real, approx_real;

    function real fp32_to_real;
        input [31:0] value;
        integer exponent;
        real magnitude;
        begin
            exponent = value[30:23];
            if (exponent == 0)
                magnitude = ($itor(value[22:0])/8388608.0) * (2.0 ** (-126));
            else
                magnitude = (1.0+$itor(value[22:0])/8388608.0) * (2.0 ** (exponent-127));
            fp32_to_real = value[31] ? -magnitude : magnitude;
        end
    endfunction

    function string value_text;
        input [31:0] value;
        begin
            if (value[30:23] == 255)
                value_text = (|value[22:0]) ? "nan" : (value[31] ? "-inf" : "inf");
            else value_text = $sformatf("%.17e", fp32_to_real(value));
        end
    endfunction

    initial begin
        if (!$value$plusargs("fp32_vectors=%s", vector_path))
            $fatal(1,"Missing +fp32_vectors=<shared .hex file>; use run_testbenches.py");
        $readmemh(vector_path, vectors);
        file_ptr = $fopen(`RESULT_CSV, "w");
        if (!file_ptr) $fatal(1,"Cannot open results CSV");
        $dumpfile(`VCD_FILE);
        $dumpvars(0, tb.dut); // Avoid dumping the large stimulus memory.
        $fdisplay(file_ptr,"Test,A,B,Acc_Result,Approx_Result,Error_Bias,Relative_Error,A_bits,B_bits,R_bits");
        for (i=0;i<NUM_CASES;i=i+1) begin
            {A,B} = vectors[i];
            #1; // 1 ns operand interval (1 GHz-equivalent stimulus)
            if (A[30:23] == 255 || B[30:23] == 255) begin
                if ((A[30:23]==255 && |A[22:0]) || (B[30:23]==255 && |B[22:0])
                    || (A[30:23]==255 && B[30:0]==0) || (B[30:23]==255 && A[30:0]==0))
                    exact_text="nan";
                else exact_text=(A[31]^B[31]) ? "-inf" : "inf";
            end else begin
                a_real=fp32_to_real(A); b_real=fp32_to_real(B);
                exact_real=a_real*b_real;
                exact_text=$sformatf("%.17e",exact_real);
            end
            if (^r === 1'bx) approx_text="unknown";
            else approx_text=value_text(r);
            // Error columns are recomputed in Python; NaN denotes unavailable.
            $fdisplay(file_ptr,"%0d,%s,%s,%s,%s,nan,nan,%08h,%08h,%08h",
                i+1,value_text(A),value_text(B),exact_text,approx_text,A,B,r);
        end
        $fclose(file_ptr); $dumpflush; #1; $finish;
    end
`ifdef DUT_NO_CONFIG_MASK
    `DESIGN_MODULE dut(.A(A),.B(B),.R(r));
`else
    `DESIGN_MODULE dut(.A(A),.B(B),.R(r),.Conf_Bit_Mask({16'b0,`CONF_MASK}));
`endif
endmodule
