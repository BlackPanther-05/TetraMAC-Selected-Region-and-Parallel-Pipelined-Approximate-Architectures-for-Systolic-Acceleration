// Approx-T proposed_base bit-exact six-bit TEP correction.
module approx_t #(parameter WIDTH=8) (
    input [WIDTH-2:0] x, y,
    
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 7;
    localparam integer OUT_SHIFT = WIDTH - 13;
    localparam integer RW = WIDTH + 1;

    wire [5:0] qx, qy;
    wire negative_x = ~x[WIDTH-2];
    wire negative_y = ~y[WIDTH-2];
    generate
        if (SHIFT > 0) begin : rounded_distance
            // Round |x - midpoint| without a WIDTH-bit absolute value.
            // For negative distances the tie rounds away from zero:
            // q = ~upper + (low <= half); positive: q = upper + guard.
            wire sticky_x, sticky_y;
            if (SHIFT > 1) begin : sticky
                assign sticky_x = |x[SHIFT-2:0];
                assign sticky_y = |y[SHIFT-2:0];
            end else begin : no_sticky
                assign sticky_x = 1'b0;
                assign sticky_y = 1'b0;
            end
            wire round_x = negative_x ? (~x[SHIFT-1] | ~sticky_x) : x[SHIFT-1];
            wire round_y = negative_y ? (~y[SHIFT-1] | ~sticky_y) : y[SHIFT-1];
            assign qx = {1'b0, (x[WIDTH-3:SHIFT] ^ {5{negative_x}})} + round_x;
            assign qy = {1'b0, (y[WIDTH-3:SHIFT] ^ {5{negative_y}})} + round_y;
        end else begin : legacy_small_width
            // Preserve the original shift/truncation semantics for WIDTH=6,7.
            wire signed [WIDTH-1:0] dx = $signed({1'b0,x}) - $signed({2'b01,{(WIDTH-2){1'b0}}});
            wire signed [WIDTH-1:0] dy = $signed({1'b0,y}) - $signed({2'b01,{(WIDTH-2){1'b0}}});
            wire [WIDTH-2:0] ax = dx[WIDTH-1] ? -dx[WIDTH-2:0] : dx[WIDTH-2:0];
            wire [WIDTH-2:0] ay = dy[WIDTH-1] ? -dy[WIDTH-2:0] : dy[WIDTH-2:0];
            assign qx = ax >> SHIFT;
            assign qy = ay >> SHIFT;
        end
    endgenerate

    // Rounded magnitudes are in [0,32]. When bit 5 is set, bits 4:0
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

    // S = x+y. Original base = S + floor(S/2) + 3*2^(WIDTH-3).
    wire [WIDTH-1:0] sum_xy = {1'b0,x} + {1'b0,y};
    localparam [RW-1:0] BASE_OFFSET = 3 << (WIDTH-3);
    wire [RW-1:0] base = {1'b0,sum_xy} + (sum_xy >> 1) + BASE_OFFSET;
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
