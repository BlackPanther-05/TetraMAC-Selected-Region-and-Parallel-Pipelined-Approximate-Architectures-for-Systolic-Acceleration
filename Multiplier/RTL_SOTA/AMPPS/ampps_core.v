//============================================================================
// AMPPS — Approximate Multiplier using Partial Product Speculation
// Reference: DATE 2024, "A Configurable Approximate Multiplier for CNNs using
// Partial Product Speculation"
//============================================================================

module ampps_core
#(parameter WIDTH = 8)
(
    input  [WIDTH-1:0] A,
    input  [WIDTH-1:0] B,
    input  [WIDTH-3:0] Conf_Bit_Mask,
    output [2*WIDTH-1:0] P
);

    function [3:0] level_from_mask;
        input [WIDTH-3:0] mask;
        integer i;
        begin
            level_from_mask = 0;
            for (i = 0; i < WIDTH-2; i = i + 1)
                if (mask[i])
                    level_from_mask = level_from_mask + 1'b1;
        end
    endfunction

    function [$clog2(WIDTH):0] leading_shift;
        input [WIDTH-1:0] val;
        input [$clog2(WIDTH):0] max_shift;
        integer i;
        reg found;
        reg [$clog2(WIDTH):0] raw_shift;
        begin
            found = 1'b0;
            raw_shift = 0;
            for (i = WIDTH-1; i >= 0; i = i - 1) begin
                if (val[i] && !found) begin
                    raw_shift = WIDTH - 1 - i;
                    found = 1'b1;
                end
            end
            if (!found)
                leading_shift = 0;
            else if (raw_shift > max_shift)
                leading_shift = max_shift;
            else
                leading_shift = raw_shift;
        end
    endfunction

    wire [3:0] level = level_from_mask(Conf_Bit_Mask);
    reg [3:0] input_shift_max;
    reg [3:0] weight_shift_max;

    always @(*) begin
        case (level)
            4'd0, 4'd1: begin input_shift_max = 4'd1; weight_shift_max = 4'd1; end // S2
            4'd2:       begin input_shift_max = 4'd1; weight_shift_max = 4'd2; end // S3
            4'd3, 4'd4: begin input_shift_max = 4'd2; weight_shift_max = 4'd2; end // S4
            default:    begin input_shift_max = 4'd3; weight_shift_max = 4'd3; end // S6
        endcase
    end

    wire [$clog2(WIDTH):0] sh_a = leading_shift(A, input_shift_max);
    wire [$clog2(WIDTH):0] sh_b = leading_shift(B, weight_shift_max);
    wire [WIDTH-1:0] a_pre = A << sh_a;
    wire [WIDTH-1:0] b_pre = B << sh_b;

    reg [2*WIDTH-1:0] pps_product;
    reg [2*WIDTH-1:0] exact_product;
    reg [WIDTH:0] col_sum;
    reg spec_flag;
    integer col;
    integer row;
    integer next_row;
    integer approx_limit;

    always @(*) begin
        exact_product = a_pre * b_pre;
        pps_product = exact_product;
        approx_limit = (WIDTH == 8) ? 6 : WIDTH-2;

        if (a_pre == 0 || b_pre == 0) begin
            pps_product = 0;
        end else begin
            for (col = 0; col < 2*WIDTH; col = col + 1) begin
                if (col < approx_limit) begin
                    col_sum = 0;
                    spec_flag = 1'b0;

                    for (row = 0; row < WIDTH; row = row + 1) begin
                        if ((col - row) >= 0 && (col - row) < WIDTH)
                            col_sum = col_sum + (a_pre[col-row] & b_pre[row]);
                    end

                    next_row = 0;
                    for (row = 0; row < WIDTH-1; row = row + 1) begin
                        if (((col + 1 - row) >= 0) && ((col + 1 - row) < WIDTH) &&
                            ((col + 1 - row - 1) >= 0) && ((col + 1 - row - 1) < WIDTH))
                            spec_flag = spec_flag |
                                ((a_pre[col+1-row] & b_pre[row]) &
                                 (a_pre[col+1-row-1] & b_pre[row+1]));
                    end

                    if (col < 4)
                        pps_product[col] = 1'b0;
                    else if (col < 6)
                        pps_product[col] = 1'b1;
                    else
                        pps_product[col] = spec_flag | col_sum[0];
                end
            end
        end
    end

    wire [$clog2(2*WIDTH):0] total_shift = sh_a + sh_b;
    assign P = pps_product >> total_shift;

endmodule
