//==============================================================
// File    : Test_Bench/RTL_proposed_Approx_t_Parallel_four_regions/tb_approx_t.v
// Description:
//   Purely combinational testbench for approx_t (no clock).
//   Supports WIDTH=8 (full sweep) and WIDTH=24 (random sampling).
//
//   Compile-time parameter  : WIDTH  (set via -Ptb_approx_t.WIDTH=N)
//   Runtime plusargs        : +level=0   +width=<8|24>
//
//   WIDTH=8  : full sweep of all 128x128 = 16,384 combinations
//   WIDTH=24 : 65,536 random input vectors (full sweep not feasible)
//
//   All CSV values are in BINARY string format.
//
//   Output paths (relative to Test_Bench/RTL_proposed_Approx_t_Parallel_four_regions/ — the vvp cwd):
//     CSV -> ../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_wW_levelL.csv
//     VCD -> ../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_wW_levelL.vcd
//
//   Bit widths per parameter:
//     WIDTH=8  : x,y=7b  f=16b  exact=14b  err=16b
//     WIDTH=24 : x,y=23b f=48b  exact=46b  err=48b
//
//   This design has one precision profile and no configuration port.
//
//   Between every test vector inputs are forced to 0 so all
//   internal nodes return to 0 -> worst-case switching for power.
//
//   VCD is explicitly flushed with $dumpflush before $finish to
//   guarantee a complete, valid VCD file for power analysis.
//==============================================================

`timescale 1ns/1ps

module tb_approx_t;

    //------------------------------------------------------------------
    // Compile-time parameter — override with -Ptb_approx_t.WIDTH=24
    //------------------------------------------------------------------
    parameter WIDTH    = 8;
    parameter PROP_DLY = 1;        // ns: 1 GHz-equivalent stimulus; not physical timing validation
    parameter SEED = 2026;
    parameter NUM_RAND = 65536;   // random vectors used for WIDTH=24

    //------------------------------------------------------------------
    // Derived widths
    //   WIDTH=8  : XY=7,  F=16,  EXACT=14
    //   WIDTH=24 : XY=23, F=48, EXACT=46
    //------------------------------------------------------------------
    localparam XY_BITS    = WIDTH - 1;
    localparam F_BITS     = 2 * WIDTH;

    localparam EXACT_BITS = 2 * (WIDTH - 1);

    //------------------------------------------------------------------
    // DUT signals
    //------------------------------------------------------------------
    reg  [WIDTH-2:0]   x;
    reg  [WIDTH-2:0]   y;

    wire [2*WIDTH-1:0] f;

    //------------------------------------------------------------------
    // DUT instantiation
    //------------------------------------------------------------------
    approx_t #(.WIDTH(WIDTH)) dut (
        .x             (x),
        .y             (y),
        
        .f             (f)
    );

    //------------------------------------------------------------------
    // Internal variables
    //------------------------------------------------------------------
    integer random_seed = SEED;
    integer         level;
    integer         width_arg;    // from +width= plusarg (for filenames)
    integer         i, j, k;
    integer         fd;


    // 64-bit arithmetic holders — wide enough for both WIDTH=8 and WIDTH=24
    // WIDTH=24 max product: (2^23-1)^2 < 2^46 — fits in 64 bits easily
    reg [63:0]  xi;
    reg [63:0]  yi;
    reg [63:0]  exact_int;
    reg [63:0]  f_int;
    reg [63:0]  abs_err;

    //------------------------------------------------------------------
    // Binary string output buffers
    // Sized for the widest case (WIDTH=24):
    //   x,y   : 23 bits -> 23 chars
    //   f,err : 48 bits -> 48 chars
    //   exact : 46 bits -> 46 chars
    // WIDTH=8 tasks write into the same buffers (use lower slice).
    //------------------------------------------------------------------
    reg [23*8-1:0]  x_bin;
    reg [23*8-1:0]  y_bin;
    reg [48*8-1:0]  f_bin;
    reg [46*8-1:0]  exact_bin;
    reg [48*8-1:0]  err_bin;

    //------------------------------------------------------------------
    // Binary string conversion tasks
    //------------------------------------------------------------------

    // 7-bit -> string (x, y for WIDTH=8)
    task to_bin7;
        input  [6:0]      val;
        output [23*8-1:0] str;
        integer b;
        begin
            str = {23*8{1'b0}};
            for (b = 0; b < 7; b = b + 1)
                str[(6-b)*8 +: 8] = val[6-b] ? "1" : "0";
        end
    endtask

    // 23-bit -> string (x, y for WIDTH=24)
    task to_bin23;
        input  [22:0]     val;
        output [23*8-1:0] str;
        integer b;
        begin
            for (b = 0; b < 23; b = b + 1)
                str[(22-b)*8 +: 8] = val[22-b] ? "1" : "0";
        end
    endtask

    // 16-bit -> string (f, err for WIDTH=8)
    task to_bin16;
        input  [15:0]     val;
        output [48*8-1:0] str;
        integer b;
        begin
            str = {48*8{1'b0}};
            for (b = 0; b < 16; b = b + 1)
                str[(15-b)*8 +: 8] = val[15-b] ? "1" : "0";
        end
    endtask

    // 48-bit -> string (f, err for WIDTH=24)
    task to_bin48;
        input  [47:0]     val;
        output [48*8-1:0] str;
        integer b;
        begin
            for (b = 0; b < 48; b = b + 1)
                str[(47-b)*8 +: 8] = val[47-b] ? "1" : "0";
        end
    endtask

    // 14-bit -> string (exact product for WIDTH=8)
    task to_bin14;
        input  [13:0]     val;
        output [46*8-1:0] str;
        integer b;
        begin
            str = {46*8{1'b0}};
            for (b = 0; b < 14; b = b + 1)
                str[(13-b)*8 +: 8] = val[13-b] ? "1" : "0";
        end
    endtask

    // 46-bit -> string (exact product for WIDTH=24)
    task to_bin46;
        input  [45:0]     val;
        output [46*8-1:0] str;
        integer b;
        begin
            for (b = 0; b < 46; b = b + 1)
                str[(45-b)*8 +: 8] = val[45-b] ? "1" : "0";
        end
    endtask

    // Endpoints, centers, and immediate neighbors of each boundary.
    function [WIDTH-2:0] boundary_value;
        input integer index;
        reg [63:0] quarter;
        begin
            quarter = 64'd1 << (WIDTH-3);
            case (index)
                0: boundary_value = 0;
                1: boundary_value = quarter-1;
                2: boundary_value = quarter;
                3: boundary_value = quarter+1;
                4: boundary_value = 2*quarter-1;
                5: boundary_value = 2*quarter;
                6: boundary_value = 2*quarter+1;
                7: boundary_value = 3*quarter-1;
                8: boundary_value = 3*quarter;
                9: boundary_value = 3*quarter+1;
                default: boundary_value = 4*quarter-1;
            endcase
        end
    endfunction

    // Include exact quantizer half-steps and their neighbors in both regions.
    function [WIDTH-2:0] rounding_boundary;
        input integer index;
        reg signed [63:0] quarter, half_step, center, delta;
        begin
            quarter = 64'd1 << (WIDTH-3);
            half_step = 64'd1 << (WIDTH-9-((WIDTH==24 && index<9) ? 1 : 0));
            center = index < 9 ? quarter : 3*quarter;
            case (index % 9)
                0: delta = -half_step-1;
                1: delta = -half_step;
                2: delta = -half_step+1;
                3: delta = -1;
                4: delta = 0;
                5: delta = 1;
                6: delta = half_step-1;
                7: delta = half_step;
                default: delta = half_step+1;
            endcase
            rounding_boundary = center + delta;
        end
    endfunction

    // Independent integer model of the region Taylor formula and rounding.
    task check_region_result;
        reg [63:0] scale, center_x, center_y, full_x, full_y;
        reg [63:0] distance_x, distance_y, q_x, q_y, correction, expected;
        reg neg_x, neg_y;
        integer shift_x, shift_y;
        begin
            scale = 64'd1 << (WIDTH-1);
            center_x = x[WIDTH-2] ? (scale*7)/4 : (scale*5)/4;
            center_y = y[WIDTH-2] ? (scale*7)/4 : (scale*5)/4;
            full_x = scale + x;
            full_y = scale + y;
            neg_x = full_x < center_x;
            neg_y = full_y < center_y;
            distance_x = neg_x ? center_x-full_x : full_x-center_x;
            distance_y = neg_y ? center_y-full_y : full_y-center_y;
            shift_x = WIDTH-8-((WIDTH==24 && !x[WIDTH-2]) ? 1 : 0);
            shift_y = WIDTH-8-((WIDTH==24 && !y[WIDTH-2]) ? 1 : 0);
            if (WIDTH == 8) begin
                q_x = distance_x;
                q_y = distance_y;
            end else begin
                q_x = (distance_x + (64'd1 << (shift_x-1))) >> shift_x;
                q_y = (distance_y + (64'd1 << (shift_y-1))) >> shift_y;
            end
            // Independent numerator uses the selected per-operand quantizer steps.
            correction = (q_x*q_y) << (shift_x+shift_y);
            expected = center_y*full_x + center_x*full_y - center_x*center_y;
            expected = (neg_x ^ neg_y) ? expected-correction : expected+correction;
            expected = expected >> (WIDTH-1);
            if (WIDTH == 8 && f !== ((full_x*full_y) >> (WIDTH-1)))
                $fatal(1, "WIDTH=8 must equal the exact normalized product after final truncation");
            if (f !== expected[2*WIDTH-1:0])
                $fatal(1, "Region mismatch: x=%0d y=%0d got=%0d expected=%0d", x, y, f, expected);
        end
    endtask

    //==================================================================
    // Main simulation body — purely event-driven, NO clock
    //==================================================================
    initial begin : sim_main

        //--------------------------------------------------------------
        // STEP 1: Read plusargs
        //--------------------------------------------------------------
        if (!$value$plusargs("level=%d", level)) begin
            $display("ERROR: Missing +level=0"); $finish;
        end
        if (!$value$plusargs("width=%d", width_arg)) begin
            $display("ERROR: Missing +width=<8|24>"); $finish;
        end
        if (level != 0) begin
            $fatal(1, "four-region supports level 0 only, got %0d", level);
        end
        if (width_arg != WIDTH || (WIDTH != 8 && WIDTH != 24)) begin
            $fatal(1, "Compile WIDTH=8 or 24 and use matching +width");
        end
        if (width_arg != 8 && width_arg != 24) begin
            $display("ERROR: width must be 8 or 24, got %0d", width_arg); $finish;
        end

        //--------------------------------------------------------------
        //   Lower 6 bits encode the level; upper bits are 0.
        //--------------------------------------------------------------
        // No configuration port: this design has one precision profile.

        //--------------------------------------------------------------
        // STEP 3: Open CSV file
        //   12 combinations: {w8, w24} x {level 0-5}
        //--------------------------------------------------------------
        if (width_arg == 8) begin
            case (level)
                0: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level0.csv","w");
                1: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level1.csv","w");
                2: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level2.csv","w");
                3: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level3.csv","w");
                4: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level4.csv","w");
                5: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w8_level5.csv","w");
            endcase
        end else begin
            case (level)
                0: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level0.csv","w");
                1: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level1.csv","w");
                2: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level2.csv","w");
                3: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level3.csv","w");
                4: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level4.csv","w");
                5: fd=$fopen("../../Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w24_level5.csv","w");
            endcase
        end

        if (fd == 0) begin
            $display("ERROR: Cannot open CSV for level %0d.", level);
            $display("       Ensure Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/ directory exists.");
            $finish;
        end

        // CSV header — all data fields are binary strings
        $fdisplay(fd, "level,x_bin,y_bin,f_approx_bin,f_exact_bin,abs_error_bin");

        //--------------------------------------------------------------
        // STEP 4: Open VCD dump
        //   $dumpfile requires a string literal so all 12 cases are
        //   enumerated explicitly.
        //   $dumpvars(0,...) captures the full design hierarchy.
        //--------------------------------------------------------------
        if (width_arg == 8) begin
            case (level)
                0: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level0.vcd");
                1: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level1.vcd");
                2: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level2.vcd");
                3: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level3.vcd");
                4: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level4.vcd");
                5: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w8_level5.vcd");
            endcase
        end else begin
            case (level)
                0: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level0.vcd");
                1: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level1.vcd");
                2: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level2.vcd");
                3: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level3.vcd");
                4: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level4.vcd");
                5: $dumpfile("../../vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w24_level5.vcd");
            endcase
        end

        // Capture ALL signals in the full hierarchy (tb + dut internals)
        $dumpvars(0, tb_approx_t);

        $display("============================================================");
        $display(" approx_t TB | WIDTH=%0d | Level=%0d",
                  WIDTH, level);
        if (WIDTH == 8)
            $display(" Mode: FULL SWEEP  (128 x 128 = 16384 combinations)");
        else
            $display(" Mode: RANDOM SAMPLE (%0d vectors)", NUM_RAND);
        $display("============================================================");

        //--------------------------------------------------------------
        // STEP 5: Initial reset — ensure outputs start from 0
        //--------------------------------------------------------------
        x = {(WIDTH-1){1'b0}};
        y = {(WIDTH-1){1'b0}};
        #(PROP_DLY);

        // Directed checks apply at both widths before the CSV sweep/sample.
        for (i=0; i<11; i=i+1) begin
            for (j=0; j<11; j=j+1) begin
                x = boundary_value(i);
                y = boundary_value(j);
                #(PROP_DLY);
                check_region_result;
            end
        end

        if (WIDTH > 8) begin
            for (i=0;i<18;i=i+1) begin
                for (j=0;j<18;j=j+1) begin
                    x=rounding_boundary(i);
                    y=rounding_boundary(j);
                    #(PROP_DLY);
                    check_region_result;
                end
            end
        end

        //--------------------------------------------------------------
        // STEP 6A: WIDTH=8 — full sweep 128 x 128
        //--------------------------------------------------------------
        if (WIDTH == 8) begin
            for (i = 0; i < 128; i = i + 1) begin
                for (j = 0; j < 128; j = j + 1) begin

                    // Apply inputs
                    x = i[6:0];
                    y = j[6:0];
                    #(PROP_DLY);

                    check_region_result;

                    // Exact reference
                    // Core reference: normalized (1.x)*(1.y), scaled by 2^(WIDTH-1).
                    xi = (64'd1 << (WIDTH-1)) + i;
                    yi = (64'd1 << (WIDTH-1)) + j;
                    exact_int = (xi * yi) >> (WIDTH-1);
                    f_int     = 64'b0;
                    f_int[2*WIDTH-1:0] = f;

                    if (f_int >= exact_int) abs_err = f_int - exact_int;
                    else                    abs_err = exact_int - f_int;

                    // Build binary strings
                    to_bin7 (x[6:0],          x_bin);
                    to_bin7 (y[6:0],          y_bin);
                    to_bin16(f[15:0],         f_bin);
                    to_bin14(exact_int[13:0], exact_bin);
                    to_bin16(abs_err[15:0],   err_bin);

                    // Write CSV row
                    $fdisplay(fd, "%0d,%0s,%0s,%0s,%0s,%0s",
                        level,
                        x_bin[7*8-1:0],
                        y_bin[7*8-1:0],
                        f_bin[16*8-1:0],
                        exact_bin[14*8-1:0],
                        err_bin[16*8-1:0]
                    );

                    // Reset to 0 — forces all internal nodes low,
                    // giving worst-case 0->value->0 toggling for power
                    x = {(WIDTH-1){1'b0}};
                    y = {(WIDTH-1){1'b0}};
                    #(PROP_DLY);

                end // j
            end // i
        end // WIDTH==8

        //--------------------------------------------------------------
        // STEP 6B: WIDTH=24 — 65,536 random vectors
        //   x,y are 23-bit unsigned. Max product = (2^23-1)^2 < 2^46.
        //   $random returns 32-bit signed; AND-mask to 23 bits.
        //--------------------------------------------------------------
        else begin
            for (k = 0; k < NUM_RAND; k = k + 1) begin

                // 23-bit random values
                xi = {$random(random_seed)} & 64'h00000000007FFFFF;
                yi = {$random(random_seed)} & 64'h00000000007FFFFF;
                // Shared 11x11 boundary/center pairs occupy the first 121 CSV rows.
                if (k < 121) begin
                    xi = boundary_value(k / 11);
                    yi = boundary_value(k % 11);
                end

                x = xi[22:0];
                y = yi[22:0];
                #(PROP_DLY);

                check_region_result;

                // Exact 46-bit product
                exact_int = (((64'd1 << (WIDTH-1)) + xi)
                           * ((64'd1 << (WIDTH-1)) + yi)) >> (WIDTH-1);

                // f is [2*WIDTH-1:0] = [47:0] for WIDTH=24
                f_int = 64'b0;
                f_int[2*WIDTH-1:0] = f;

                if (f_int >= exact_int) abs_err = f_int - exact_int;
                else                    abs_err = exact_int - f_int;

                // Build binary strings
                to_bin23(x[22:0],         x_bin);
                to_bin23(y[22:0],         y_bin);
                to_bin48(f_int[47:0],     f_bin);
                to_bin46(exact_int[45:0], exact_bin);
                to_bin48(abs_err[47:0],   err_bin);

                // Write CSV row
                $fdisplay(fd, "%0d,%0s,%0s,%0s,%0s,%0s",
                    level,
                    x_bin[23*8-1:0],
                    y_bin[23*8-1:0],
                    f_bin[48*8-1:0],
                    exact_bin[46*8-1:0],
                    err_bin[48*8-1:0]
                );

                // Reset to 0 — worst-case switching activity
                x = {(WIDTH-1){1'b0}};
                y = {(WIDTH-1){1'b0}};
                #(PROP_DLY);

            end // k
        end // WIDTH==24

        //--------------------------------------------------------------
        // STEP 7: Close CSV and flush VCD completely before finishing.
        //
        // CRITICAL: $dumpflush forces iverilog to write all pending VCD
        // data to disk. Without this, the VCD may be truncated/incomplete
        // When signals are not flushed and $finish is called,
        // the VCD file may be incomplete or truncated.
        // The #1 delay gives the simulator time to process
        // the flush before $finish terminates the simulation.
        //--------------------------------------------------------------
        $fclose(fd);
        $dumpflush;           // flush all VCD buffers to disk
        #1;                   // allow flush to complete before $finish
        $dumpoff;             // cleanly stop VCD recording

        $display("============================================================");
        $display(" WIDTH=%0d Level=%0d DONE.", WIDTH, level);
        $display(" CSV  -> Simulation_Results/RTL_proposed_Approx_t_Parallel_four_regions/results_w%0d_level%0d.csv",
                  width_arg, level);
        $display(" VCD  -> vcd/RTL_proposed_Approx_t_Parallel_four_regions/RTL_proposed_Approx_t_Parallel_four_regions_w%0d_level%0d.vcd (flushed)",
                  width_arg, level);
        $display("============================================================");
        $finish;

    end // sim_main

endmodule
