
// Guard-preserving interface for format wrappers. The public approx_t core
// in approx_t.v retains its established ports, parameter and default precision.
// This companion returns floor(2^(WIDTH-1+OUTPUT_FRAC) * normalized_product).
// The extra fraction bits are consumed by final format conversion, not dropped early.
// Region-adaptive Taylor correction, qualified at WIDTH=8 and WIDTH=24.
// WIDTH=24 refines distances about lower centers; WIDTH=8 already computes the
// exact truncated normalized product and keeps the established datapath.
// Other widths keep the previous implementation until separately qualified.
module approx_t_guarded #(parameter WIDTH=8, parameter OUTPUT_FRAC=0) (
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 initial begin
  if(OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
   $fatal(1,"OUTPUT_FRAC must be in [0,WIDTH-1]");
 end
 generate if (WIDTH != 24) begin : precision_preserved
  approx_t_previous_precision_guarded #(WIDTH,OUTPUT_FRAC) core(x,y,f);
 end else begin : adaptive_large
  approx_t_region_adaptive_guarded #(WIDTH,OUTPUT_FRAC) core(x,y,f);
 end endgenerate
endmodule

// Local correction profile (fine step S/256, coarse step S/128):
// region 00: fine/fine; 01: fine/coarse; 10: coarse/fine; 11: coarse/coarse.
// f0 stays cy*X+cx*Y-cx*cy in every region. No region has a fitted offset.
module approx_t_region_adaptive_guarded #(parameter WIDTH=24, parameter OUTPUT_FRAC=0) (
 input [WIDTH-2:0] x,y, output [2*WIDTH-1:0] f
);
 localparam integer SHIFT=WIDTH-9;
 localparam integer MIN_GUARD=(WIDTH<15)?17-WIDTH:2;
 localparam integer GUARD=(OUTPUT_FRAC>MIN_GUARD)?OUTPUT_FRAC:MIN_GUARD;
 localparam integer IW=WIDTH+1+GUARD;
 localparam integer CS=WIDTH-17+GUARD;
 wire rx=x[WIDTH-2], ry=y[WIDTH-2];
 wire [WIDTH-3:0] u=x[WIDTH-3:0],v=y[WIDTH-3:0];
 wire nx=~u[WIDTH-3],ny=~v[WIDTH-3];
 wire [6:0] fx,fy;
 wire [5:0] cx,cy;
 generate if(SHIFT==0) begin : fine_integer
  assign fx=nx?({1'b0,~u[5:0]}+7'd1):{1'b0,u[5:0]};
  assign fy=ny?({1'b0,~v[5:0]}+7'd1):{1'b0,v[5:0]};
 end else begin : fine_rounded
  wire sx,sy;
  if(SHIFT>1) begin : sticky
   assign sx=|u[SHIFT-2:0]; assign sy=|v[SHIFT-2:0];
  end else begin
   assign sx=0; assign sy=0;
  end
  wire ax=nx?(~u[SHIFT-1]|~sx):u[SHIFT-1];
  wire ay=ny?(~v[SHIFT-1]|~sy):v[SHIFT-1];
  assign fx={1'b0,(u[WIDTH-4:SHIFT]^{6{nx}})}+ax;
  assign fy={1'b0,(v[WIDTH-4:SHIFT]^{6{ny}})}+ay;
 end endgenerate
 wire coarse_sx,coarse_sy;
 generate if(SHIFT>0) begin
 assign coarse_sx=|u[SHIFT-1:0]; assign coarse_sy=|v[SHIFT-1:0];
 end else begin
 assign coarse_sx=0; assign coarse_sy=0;
 end endgenerate
 // Coarse rounding uses a step twice the fine step.
 wire bx=nx?(~u[SHIFT]|~coarse_sx):u[SHIFT];
 wire by=ny?(~v[SHIFT]|~coarse_sy):v[SHIFT];
 assign cx={1'b0,(u[WIDTH-4:SHIFT+1]^{5{nx}})}+bx;
 assign cy={1'b0,(v[WIDTH-4:SHIFT+1]^{5{ny}})}+by;
 // Express both quantizers in fine-step units. Coarse results are doubled,
 // so one product and one rescaling serve all four region functions.
 wire [6:0] qx=rx?{cx,1'b0}:fx;
 wire [6:0] qy=ry?{cy,1'b0}:fy;
 // A 6x6 low-part product plus endpoint shifts replaces the previous 5x5.
 // Total mapped cost is kept below the previous core by the fused CSA base.
 (* use_dsp="no" *) wire [11:0] small_product=qx[5:0]*qy[5:0];
 wire [13:0] product={2'b0,small_product}
  | {1'b0,(qy&{7{qx[6]}}),6'b0}
  | {2'b0,(qx[5:0]&{6{qy[6]}}),6'b0};
 wire [IW-1:0] pe=product;
 wire [IW-1:0] magnitude=pe<<CS;
 wire sub=nx^ny;
 wire [IW-1:0] correction=magnitude^{IW{sub}};
 wire [IW-1:0] ue=u,ve=v;
 wire [IW-1:0] uv=ue+ve;
 // Selected Taylor base = 5*(u+v)/4 + ry*u/2 + rx*v/2 + k*S/16,
 // k=15,23,23,35. All terms and compensation enter one carry-save tree.
 wire [IW-1:0] t0=uv<<GUARD;
 wire [IW-1:0] t1=uv<<(GUARD-2);
 wire [IW-1:0] t2=ry?(ue<<(GUARD-1)):0;
 wire [IW-1:0] t3=rx?(ve<<(GUARD-1)):0;
 wire [5:0] k=rx?(ry?6'd35:6'd23):(ry?6'd23:6'd15);
 wire [IW-1:0] ke=k;
 wire [IW-1:0] offset=(ke<<(WIDTH-5+GUARD)) | sub;
 // The offset is aligned above bit zero; OR inserts the subtraction carry.
 // Six operands: combine the selected Taylor terms and compensation with
 // a shared carry-save tree, followed by exactly one carry-propagating adder.
 wire [IW-1:0] a0=t0^t1^t2;
 wire [IW-1:0] a1=((t0&t1)|(t0&t2)|(t1&t2))<<1;
 wire [IW-1:0] b0=t3^offset^correction;
 wire [IW-1:0] b1=((t3&offset)|(t3&correction)|(offset&correction))<<1;
 wire [IW-1:0] c0=a0^a1^b0;
 wire [IW-1:0] c1=((a0&a1)|(a0&b0)|(a1&b0))<<1;
 wire [IW-1:0] d0=c0^c1^b1;
 wire [IW-1:0] d1=((c0&c1)|(c0&b1)|(c1&b1))<<1;
 wire [IW-1:0] result=d0+d1;
 assign f=result >> (GUARD-OUTPUT_FRAC);
endmodule

// Four TEPs: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75).
// x,y are fractional integers with scale S=2^(WIDTH-1).
// Four Taylor bases run in parallel. Local distances, correction product and
// final addition are identical across lanes and are computed only once.
module approx_t_previous_precision_guarded #(parameter WIDTH=8, parameter OUTPUT_FRAC=0) (
    input [WIDTH-2:0] x, y,
    
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 8; // step S/128; local q in [0,32]
    localparam integer MIN_GUARD = (WIDTH < 13) ? (15-WIDTH) : 2;
    localparam integer GUARD = OUTPUT_FRAC > MIN_GUARD ? OUTPUT_FRAC : MIN_GUARD;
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
    assign f = result >> (GUARD-OUTPUT_FRAC);
endmodule

// Exact small-format specialization of the same four-region Taylor identity.
// Map raw A to X=1+A/2^WIDTH. TEPs 1.25/1.75 correspond to raw centers
// C/3C, C=2^(WIDTH-2). Compensation needs only a (WIDTH-2)^2 product.
// Full integer precision is retained; no leading-one/shifter path is needed.
module approx_t_integer_product #(parameter WIDTH=8)(
 input [WIDTH-1:0] A,B, output [2*WIDTH-1:0] R
);
 localparam IW=2*WIDTH+1;
 wire [WIDTH-2:0] u=A[WIDTH-2:0],v=B[WIDTH-2:0];
 wire nx=~u[WIDTH-2],ny=~v[WIDTH-2];
 wire [WIDTH-2:0] qx=nx?({1'b0,~u[WIDTH-3:0]}+1'b1):{1'b0,u[WIDTH-3:0]};
 wire [WIDTH-2:0] qy=ny?({1'b0,~v[WIDTH-3:0]}+1'b1):{1'b0,v[WIDTH-3:0]};
 (* use_dsp="no" *) wire [2*WIDTH-5:0] low=qx[WIDTH-3:0]*qy[WIDTH-3:0];
 wire [IW-1:0] xe=qx,ye=qy,le=low;
 wire [IW-1:0] magnitude=le | ((qx[WIDTH-2]?ye:0)<<(WIDTH-2))
  | ((qy[WIDTH-2]? (xe & ((1<<(WIDTH-2))-1)):0)<<(WIDTH-2));
 wire [IW-1:0] ue=u,ve=v;
 wire [IW-1:0] t0=(ue+ve)<<(WIDTH-2);
 wire [IW-1:0] t1=B[WIDTH-1]?(ue<<(WIDTH-1)):0;
 wire [IW-1:0] t2=A[WIDTH-1]?(ve<<(WIDTH-1)):0;
 localparam [IW-1:0] CENTER_SQUARED=1<<(2*WIDTH-4);
 wire subtract=nx^ny;
 wire [IW-1:0] offset=((A[WIDTH-1]&&B[WIDTH-1])?3*CENTER_SQUARED:-CENTER_SQUARED) | subtract;
 wire [IW-1:0] correction=magnitude^{IW{subtract}};
 wire [IW-1:0] s0=t0^t1^t2;
 wire [IW-1:0] c0=((t0&t1)|(t0&t2)|(t1&t2))<<1;
 wire [IW-1:0] s1=s0^c0^offset;
 wire [IW-1:0] c1=((s0&c0)|(s0&offset)|(c0&offset))<<1;
 wire [IW-1:0] s2=s1^c1^correction;
 wire [IW-1:0] c2=((s1&c1)|(s1&correction)|(c1&correction))<<1;
 wire [IW-1:0] result=s2+c2;
 assign R=result[2*WIDTH-1:0];
endmodule
