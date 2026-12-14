//============================================================================
// PCTM — Partial Carry Truncation Multiplier
// Reference: AEU 2025, "Approximate multiplier design and error estimate
// model based on partial carry truncation"
//============================================================================

module pctm_core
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

    wire [3:0] level = level_from_mask(Conf_Bit_Mask);
    reg [4:0] trunc_cols;

    always @(*) begin
        case (level)
            4'd0, 4'd1: trunc_cols = (WIDTH == 8) ? 5'd3  : (WIDTH/2 - 1);
            4'd2:       trunc_cols = (WIDTH == 8) ? 5'd8  : (WIDTH - 1);
            4'd3:       trunc_cols = (WIDTH == 8) ? 5'd10 : (WIDTH + 1);
            4'd4:       trunc_cols = (WIDTH == 8) ? 5'd12 : (WIDTH + 3);
            default:    trunc_cols = (2*WIDTH > 15) ? 5'd15 : (2*WIDTH-1);
        endcase
    end

    reg [2*WIDTH-1:0] result;
    reg [WIDTH:0] col_sum;
    reg [WIDTH:0] carry;
    reg col_or;
    integer col;
    integer row;

    always @(*) begin
        result = 0;
        carry = 0;

        for (col = 0; col < 2*WIDTH; col = col + 1) begin
            col_sum = carry;
            col_or = 1'b0;

            for (row = 0; row < WIDTH; row = row + 1) begin
                if ((col - row) >= 0 && (col - row) < WIDTH) begin
                    col_sum = col_sum + (A[col-row] & B[row]);
                    col_or = col_or | (A[col-row] & B[row]);
                end
            end

            if (col < trunc_cols) begin
                result[col] = col_or;
                carry = 0;
            end else begin
                result[col] = col_sum[0];
                carry = col_sum >> 1;
            end
        end
    end

    assign P = result;

endmodule
