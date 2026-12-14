// Four TEPs: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75).
// x,y are fractional integers with scale S=2^(WIDTH-1).
// Four Taylor bases run in parallel. Local distances, correction product and
// final addition are identical across lanes and are computed only once.
// Conf_Bit_Mask is retained for compatibility; this core has one precision mode.
module approx_t #(parameter WIDTH=8) (
    input [WIDTH-2:0] x, y,
    input [WIDTH-3:0] Conf_Bit_Mask,
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 8; // step S/128; local q in [0,32]
    localparam integer GUARD = (WIDTH < 13) ? (15-WIDTH) : 2;
    localparam integer IW = WIDTH + 1 + GUARD;
    localparam integer BW = WIDTH + 3; // Taylor bases in quarter-output units
    localparam integer CORR_SHIFT = WIDTH - 15 + GUARD;
    initial begin
        if (WIDTH < 8) $fatal(1,"Four-region Approx-T requires WIDTH >= 8");
    end

    wire [WIDTH-3:0] u = x[WIDTH-3:0];
    wire [WIDTH-3:0] v = y[WIDTH-3:0];
    wire negative_x = ~u[WIDTH-3];
    wire negative_y = ~v[WIDTH-3];
    wire [5:0] qx, qy;
    generate
        if (SHIFT == 0) begin : integer_distance
            // WIDTH=8: distances are exact integers; no rounding is needed.
            assign qx = negative_x ? ({1'b0,~u[4:0]} + 6'd1) : {1'b0,u[4:0]};
            assign qy = negative_y ? ({1'b0,~v[4:0]} + 6'd1) : {1'b0,v[4:0]};
        end else begin : rounded_distance
            wire sticky_x, sticky_y;
            if (SHIFT > 1) begin : sticky
                assign sticky_x = |u[SHIFT-2:0];
                assign sticky_y = |v[SHIFT-2:0];
            end else begin : no_sticky
                assign sticky_x = 1'b0;
                assign sticky_y = 1'b0;
            end
            wire round_x = negative_x ? (~u[SHIFT-1] | ~sticky_x) : u[SHIFT-1];
            wire round_y = negative_y ? (~v[SHIFT-1] | ~sticky_y) : v[SHIFT-1];
            assign qx = {1'b0,(u[WIDTH-4:SHIFT] ^ {5{negative_x}})} + round_x;
            assign qy = {1'b0,(v[WIDTH-4:SHIFT] ^ {5{negative_y}})} + round_y;
        end
    endgenerate

    // Same 5x5 multiplier and disjoint endpoint terms as the single-TEP core.
    // q=32 has zero lower bits, so endpoint products are shifts, not 6x6 multiplies.
    (* use_dsp = "no" *) wire [9:0] small_product = qx[4:0] * qy[4:0];
    wire [11:0] product = {2'b00,small_product}
        | {1'b0,(qy & {6{qx[5]}}),5'b0}
        | {2'b00,(qx[4:0] & {5{qy[5]}}),5'b0};
    wire [IW-1:0] product_extended = product;
    wire [IW-1:0] magnitude = product_extended << CORR_SHIFT;

    // For local u,v in [0,S/2), the four bases share:
    // base00 = 5*(u+v)/4 + 15*S/16
    // base01 = base00 + u/2 + S/2
    // base10 = base00 + v/2 + S/2
    // base11 = base00 + (u+v)/2 + 5*S/4.
    // Retain exact quarter bits; do not truncate each term separately.
    wire [BW-1:0] u_ext = u;
    wire [BW-1:0] v_ext = v;
    wire [BW-1:0] sum_uv = u_ext + v_ext;
    localparam [BW-1:0] OFFSET00 = 15 << (WIDTH-3);
    localparam [BW-1:0] OFFSET_HALF = 1 << WIDTH;
    localparam [BW-1:0] OFFSET_BOTH = 5 << (WIDTH-1);
    wire [BW-1:0] base4 [0:3];
    assign base4[0] = (sum_uv << 2) + sum_uv + OFFSET00;
    assign base4[1] = base4[0] + (u_ext << 1) + OFFSET_HALF;
    assign base4[2] = base4[0] + (v_ext << 1) + OFFSET_HALF;
    assign base4[3] = base4[0] + (sum_uv << 1) + OFFSET_BOTH;
    wire [BW-1:0] selected_base4 = base4[{x[WIDTH-2],y[WIDTH-2]}];
    wire [IW-1:0] base_extended = selected_base4;
    wire [IW-1:0] base = base_extended << (GUARD-2);

    // Preserve fractional base and signed correction through one shared CSA
    // and carry-propagating adder. Floor only once at the final output.
    wire subtract_bias = negative_x ^ negative_y;
    wire [IW-1:0] signed_magnitude = magnitude ^ {IW{subtract_bias}};
    wire [IW-1:0] subtract_word = {{(IW-1){1'b0}},subtract_bias};
    wire [IW-1:0] csa_sum = base ^ signed_magnitude ^ subtract_word;
    wire [IW-1:0] csa_carry = (base & signed_magnitude)
                           | (base & subtract_word)
                           | (signed_magnitude & subtract_word);
    wire [IW-1:0] result = csa_sum + {csa_carry[IW-2:0],1'b0};
    assign f = {{(WIDTH-1){1'b0}},result[IW-1:GUARD]};
endmodule
