# Export actual placed-site and routed-PIP tile coordinates. Python renders PNGs
# without requiring a GUI/display; routed.dcp retains full Vivado device views.
if {$argc != 1} {error "Usage: images.tcl config.tcl"}
source [lindex $argv 0]
open_checkpoint $CHECKPOINT
set fd [open $OUTPUT_DIR/placement.csv w]
puts $fd "cell,tile_x,tile_y,primitive"
foreach cell [get_cells -hier -filter {IS_PRIMITIVE == 1}] {
 set site [get_sites -quiet -of_objects $cell]
 if {![llength $site]} {continue}
 set tile [lindex [get_tiles -of_objects [lindex $site 0]] 0]
 if {[regexp {_X([0-9]+)Y([0-9]+)$} $tile -> x y]} {
  set name [string map {\" \"\"} $cell]
  puts $fd "\"$name\",$x,$y,[get_property REF_NAME $cell]"
 }
}
close $fd
set counts [dict create]
foreach pip [get_pips -of_objects [get_nets -hier]] {
 set tile [lindex [split $pip /] 0]
 if {[regexp {_X([0-9]+)Y([0-9]+)$} $tile -> x y]} {dict incr counts "$x,$y"}
}
set fd [open $OUTPUT_DIR/routed_tiles.csv w]
puts $fd "tile_x,tile_y,pip_count"
dict for {xy count} $counts {puts $fd "$xy,$count"}
close $fd
exit
