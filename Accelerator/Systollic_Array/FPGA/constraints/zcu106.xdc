# ZCU106 / XCZU7EV-2: registered, out-of-context IP characterization.
# PERIOD_NS is set by the routed timing search. No board pin assumptions.
create_clock -name benchmark_clk -period $PERIOD_NS [get_ports clk]
set_clock_uncertainty -setup 0.100 [get_clocks benchmark_clk]
set_clock_uncertainty -hold 0.040 [get_clocks benchmark_clk]
# Inputs launch on the falling edge, matching the VCD-replay bench.
set data_in [get_ports -filter {DIRECTION == IN && NAME != clk}]
set_input_delay -clock benchmark_clk -clock_fall -max [expr {0.20*$PERIOD_NS}] $data_in
set_input_delay -clock benchmark_clk -clock_fall -min 0.100 $data_in
set_output_delay -clock benchmark_clk -max [expr {0.20*$PERIOD_NS}] [get_ports -filter {DIRECTION == OUT}]
set_output_delay -clock benchmark_clk -min 0.100 [get_ports -filter {DIRECTION == OUT}]
set_load 0.050 [get_ports -filter {DIRECTION == OUT}]

# Fixed, reproducible global clock-buffer source for OOC clock-delay analysis.
set_property HD.CLK_SRC BUFGCE_X0Y0 [get_ports clk]
