// Four independent Taylor regions for normalized operands in [1,2).
// Region order: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75).
// x,y encode the fractional parts with scale S=2^(WIDTH-1).
// All lanes run in parallel; the two fractional MSBs select the result.
// Conf_Bit_Mask is retained for compatibility and is ignored, as before.
module approx_t #(parameter WIDTH=8) (
    input [WIDTH-2:0] x, y,
    input [WIDTH-3:0] Conf_Bit_Mask,
    output [2*WIDTH-1:0] f
);
    wire [2*WIDTH-1:0] region_result [0:3];
    genvar region;
    generate
        for (region=0; region<4; region=region+1) begin : regions
            approx_t_four_region_lane #(
                .WIDTH(WIDTH), .REGION_X(region/2), .REGION_Y(region%2)
            ) lane (
                .x(x[WIDTH-3:0]), .y(y[WIDTH-3:0]), .f(region_result[region])
            );
        end
    endgenerate
    assign f = region_result[{x[WIDTH-2], y[WIDTH-2]}];
endmodule

// Each lane reconstructs its own region's fractional operands from local
// coordinates. The local midpoint is S/4, so |distance| <= S/4.
module approx_t_four_region_lane #(
    parameter WIDTH=8, parameter integer REGION_X=0, REGION_Y=0
) (
    input [WIDTH-3:0] x, y,
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 7;
    localparam integer OUT_SHIFT = WIDTH - 13;
    localparam integer RW = WIDTH + 1;
    // Supported widths: WIDTH >= 8 (including the existing 8/24-bit benches).
    initial begin
        if (WIDTH < 8) $fatal(1, "Four-region Approx-T requires WIDTH >= 8");
    end
    wire negative_x = ~x[WIDTH-3];
    wire negative_y = ~y[WIDTH-3];
    wire sticky_x, sticky_y;
    generate
        if (SHIFT > 1) begin : sticky
            assign sticky_x = |x[SHIFT-2:0];
            assign sticky_y = |y[SHIFT-2:0];
        end else begin : no_sticky
            assign sticky_x = 1'b0;
            assign sticky_y = 1'b0;
        end
    endgenerate
    // Same absolute-distance rounding as the single-TEP core, including
    // ties away from zero. Preserve the original quantization step S/64.
    wire round_x = negative_x ? (~x[SHIFT-1] | ~sticky_x) : x[SHIFT-1];
    wire round_y = negative_y ? (~y[SHIFT-1] | ~sticky_y) : y[SHIFT-1];
    wire [5:0] qx = {2'b00, (x[WIDTH-4:SHIFT] ^ {4{negative_x}})} + round_x;
    wire [5:0] qy = {2'b00, (y[WIDTH-4:SHIFT] ^ {4{negative_y}})} + round_y;

    // Selected-region magnitudes are in [0,16]. The original [0,32]
    // correction product structure is retained. When bit 5 is set, bits 4:0
    // are zero. A 5x5 product plus disjoint endpoint terms is exact;
    // OR combines these terms without another carry-propagating adder.
    (* use_dsp = "no" *) wire [9:0] small_product = qx[4:0] * qy[4:0];
    wire [11:0] product = {2'b00,small_product}
        | ({1'b0, (qy & {6{qx[5]}}), 5'b0})
        | ({2'b00, (qx[4:0] & {5{qy[5]}}), 5'b0});
    wire [RW-1:0] product_extended = product;
    wire [RW-1:0] magnitude;
    generate
        if (OUT_SHIFT >= 0) begin : scale_left
            assign magnitude = product_extended << OUT_SHIFT;
        end else begin : scale_right
            // Shift before narrowing: low WIDTH must retain all product bits.
            assign magnitude = product >> (-OUT_SHIFT);
        end
    endgenerate

    // c_x=A/4, c_y=B/4. In fractional input units (S=2^(WIDTH-1)):
    // base = floor((B*x + A*y)/4) + S*(4*A+4*B-A*B)/16.
    // Keep two fractional guard bits until the weighted sum is complete.
    localparam integer BW = WIDTH + 4;
    localparam integer A = REGION_X ? 7 : 5;
    localparam integer B = REGION_Y ? 7 : 5;
    wire [BW-1:0] full_x = {REGION_X[0], x};
    wire [BW-1:0] full_y = {REGION_Y[0], y};
    wire [BW-1:0] weighted_x = REGION_Y
        ? (full_x << 3) - full_x : (full_x << 2) + full_x;
    wire [BW-1:0] weighted_y = REGION_X
        ? (full_y << 3) - full_y : (full_y << 2) + full_y;
    wire [BW-1:0] weighted_sum = weighted_x + weighted_y;
    localparam [RW-1:0] BASE_OFFSET = (4*A + 4*B - A*B) << (WIDTH-5);
    wire [RW-1:0] base = (weighted_sum >> 2) + BASE_OFFSET;
    wire subtract_bias = negative_x ^ negative_y;
    wire [RW-1:0] signed_magnitude = magnitude ^ {RW{subtract_bias}};

    // Compress the three final operands before the only carry-propagating
    // addition. This is a bit-exact 3:2 carry-save adder:
    // base + signed_magnitude + subtract_bias = csa_sum + (csa_carry << 1).
    // Unlike the chained '+' expression, both CSA outputs are generated in
    // parallel, removing one serial carry chain from the correction path.
    wire [RW-1:0] subtract_bias_word = {{(RW-1){1'b0}}, subtract_bias};
    wire [RW-1:0] csa_sum = base ^ signed_magnitude ^ subtract_bias_word;
    wire [RW-1:0] csa_carry = (base & signed_magnitude)
                            | (base & subtract_bias_word)
                            | (signed_magnitude & subtract_bias_word);
    wire [RW-1:0] result = csa_sum + {csa_carry[RW-2:0], 1'b0};
    // The corrected value is nonnegative and fits WIDTH+1 bits.
    assign f = {{(WIDTH-1){1'b0}},result};
endmodule
