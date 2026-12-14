# Source this before the existing Genus run script. Paths are anchored here,
# so report directories match when the run uses this multiplier as its cwd.
set multiplier_root [file dirname [file normalize [info script]]]
foreach rtl_dir [glob -types d -directory [file join $multiplier_root rtl] *] {
    set design [file tail $rtl_dir]
    foreach stage {post_elaboration generic mapped opt} {
        set target [file join $multiplier_root genus reports $design tsmc_22nm $stage]
        file mkdir $target
        set probe [file join $target .genus_write_probe_[pid]]
        if {[catch {set stream [open $probe w]} problem]} {
            error "Report directory is not writable: $target ($problem)"
        }
        close $stream
        file delete $probe
    }
    foreach stage {generic mapped opt} {
        file mkdir [file join $multiplier_root genus synthesis $design tsmc_22nm $stage]
    }
    file mkdir [file join $multiplier_root genus lec $design tsmc_22nm]
    file mkdir [file join $multiplier_root genus logs]

}
puts "Genus report directories created and write-checked under $multiplier_root/genus"
