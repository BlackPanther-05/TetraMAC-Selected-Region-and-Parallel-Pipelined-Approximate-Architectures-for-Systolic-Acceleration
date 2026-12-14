# One independent synthesis/place/route trial. Python owns the frequency search.
if {$argc != 1} {error "Usage: implement.tcl config.tcl"}
source [lindex $argv 0]
if {$DSP_MODE ne "without_dsp"} {error "This flow supports DSP-free implementations only"}
set_param general.maxThreads $THREADS
file mkdir $TRIAL_DIR
create_project -force benchmark $TRIAL_DIR/project -part $PART
set_property target_language Verilog [current_project]
set_property source_mgmt_mode None [current_project]
add_files -norecurse $SOURCES
set_property file_type SystemVerilog [get_files $SOURCES]
set_property top fpga_top [current_fileset]
add_files -fileset constrs_1 -norecurse $XDC
set_property used_in_synthesis true [get_files $XDC]
update_compile_order -fileset sources_1
# Read timing before synthesis, with a real register-to-register clock domain.
read_xdc $XDC
set max_dsp 0
synth_design -top fpga_top -part $PART -mode out_of_context -flatten_hierarchy rebuilt -directive PerformanceOptimized -max_dsp $max_dsp
opt_design -directive Explore
place_design -directive ExtraNetDelay_high
phys_opt_design -directive AggressiveExplore
route_design -directive AggressiveExplore
phys_opt_design -directive ExploreWithAggressiveHoldFix
# Route again after post-route optimization to ensure no stale/unrouted nets.
route_design -directive Explore
report_timing_summary -delay_type min_max -report_unconstrained -check_timing_verbose -file $TRIAL_DIR/timing_summary.rpt
report_timing -delay_type max -max_paths 20 -path_type full_clock_expanded -file $TRIAL_DIR/setup_paths.rpt
report_timing -delay_type min -max_paths 20 -path_type full_clock_expanded -file $TRIAL_DIR/hold_paths.rpt
report_pulse_width -file $TRIAL_DIR/pulse_width.rpt
report_utilization -hierarchical -file $TRIAL_DIR/utilization.rpt
report_route_status -file $TRIAL_DIR/route_status.rpt
report_drc -file $TRIAL_DIR/drc.rpt
report_methodology -file $TRIAL_DIR/methodology.rpt
set nf [open $TRIAL_DIR/net_names.txt w]
foreach net [get_nets -hier] {puts $nf [get_property NAME $net]}
close $nf
write_checkpoint -force $TRIAL_DIR/routed.dcp
write_verilog -force -mode timesim -sdf_anno false $TRIAL_DIR/routed.v
write_sdf -force $TRIAL_DIR/routed.sdf
set setup [get_timing_paths -delay_type max -max_paths 1]
set hold [get_timing_paths -delay_type min -max_paths 1]
if {![llength $setup] || ![llength $hold]} {error "Missing constrained setup/hold paths"}
set fd [open $TRIAL_DIR/metrics.tsv w]
foreach {key value} [list period_ns $PERIOD_NS wns_ns [get_property SLACK $setup] whs_ns [get_property SLACK $hold] datapath_delay_ns [get_property DATAPATH_DELAY $setup]] {puts $fd "$key\t$value"}
foreach {key expression} {
 luts {REF_NAME =~ LUT*}
 flip_flops {REF_NAME =~ FD*}
 dsps {REF_NAME =~ DSP*}
 brams {REF_NAME =~ RAMB*}
 carry_cells {REF_NAME =~ CARRY*}
} {puts $fd "$key\t[llength [get_cells -hier -filter $expression]]"}
puts $fd "unrouted_nets\t[llength [get_nets -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL || ROUTE_STATUS == CONFLICTS}]]"
set registers [all_registers -clock benchmark_clk]
set regpath [get_timing_paths -from $registers -to $registers -delay_type max -max_paths 1]
if {![llength $regpath]} {error "No register-to-register computation path"}
puts $fd "core_datapath_delay_ns\t[get_property DATAPATH_DELAY $regpath]"
puts $fd "core_wns_ns\t[get_property SLACK $regpath]"
puts $fd "vivado_version\t[version -short]"
close $fd
close_project
exit
