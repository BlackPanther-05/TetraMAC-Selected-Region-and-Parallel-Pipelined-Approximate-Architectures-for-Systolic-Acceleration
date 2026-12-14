if {$argc != 1} {error "Usage: power.tcl config.tcl"}
source [lindex $argv 0]
open_checkpoint $CHECKPOINT
set nf [open $OUTPUT_DIR/net_names.txt w]
foreach net [get_nets -hier] {puts $nf [get_property NAME $net]}
close $nf
set_operating_conditions -process maximum -ambient_temp $AMBIENT_C
read_saif -strip_path fpga_top -out_file $OUTPUT_DIR/saif_annotation.rpt $SAIF
report_power -verbose -hier all -file $OUTPUT_DIR/power.rpt
report_power -format xml -file $OUTPUT_DIR/power.xml
report_switching_activity -static_probability -signal_rate -toggle_rate -file $OUTPUT_DIR/switching_activity.rpt [get_nets -hier]
report_operating_conditions -file $OUTPUT_DIR/operating_conditions.rpt
exit
