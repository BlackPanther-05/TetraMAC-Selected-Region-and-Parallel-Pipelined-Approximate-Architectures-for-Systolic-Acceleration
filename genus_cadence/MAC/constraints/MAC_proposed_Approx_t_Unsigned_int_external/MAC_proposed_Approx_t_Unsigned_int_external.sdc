# ==============================================================================
# Common multiplier timing constraints for TSMC 22nm
# Target clock / combinational reference: 1 GHz (period 1.000 ns)
# Identical file for every packaged design; RTL is unchanged.
# ==============================================================================

# Find the optional clock from existing inputs instead of querying a missing
# port. Combinational multipliers use a virtual clock for their I/O budget.
set multiplier_all_inputs [all_inputs]
set multiplier_clk_port [remove_from_collection $multiplier_all_inputs $multiplier_all_inputs]
foreach_in_collection multiplier_input $multiplier_all_inputs {
    if {[get_object_name $multiplier_input] eq "clk"} {
        set multiplier_clk_port $multiplier_input
    }
}
if {[sizeof_collection $multiplier_clk_port] > 0} {
    create_clock -name clk -period 1.000 $multiplier_clk_port
} else {
    create_clock -name clk -period 1.000
}
set_clock_uncertainty 0.050 [get_clocks clk]
set_clock_transition 0.020 [get_clocks clk]

# Apply the same 10% input budget, excluding only a real clock input.
# rst/reset, when present, remain timed inputs: these multiplier pipelines
# use synchronous reset, so no blanket asynchronous-reset false path is valid.
set in_ports [remove_from_collection $multiplier_all_inputs $multiplier_clk_port]
if {[sizeof_collection $in_ports] > 0} {
    set_input_delay 0.100 -clock clk $in_ports
}

# Apply the same 10% output budget for both real and virtual clocks.
set out_ports [all_outputs]
if {[sizeof_collection $out_ports] > 0} {
    set_output_delay 0.100 -clock clk $out_ports
}
