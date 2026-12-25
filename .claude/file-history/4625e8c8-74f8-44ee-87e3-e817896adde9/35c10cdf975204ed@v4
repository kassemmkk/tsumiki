# SimKit for xschem: simulation, corners, Monte Carlo, bias/stress cards, DRC, LVS
# and layout, in one panel on the right of the schematic.
#
# Load it from an xschemrc:
#   set SIMKIT_DIR /path/to/xschem/simkit
#   lappend tcl_files $SIMKIT_DIR/simkit.tcl
# The heavy lifting is simkit.py (next to this file), run as a child process.

namespace eval simkit {
  variable dir [file dirname [file normalize [info script]]]
  variable py python3
  variable ncpu 4
  catch {set ncpu [exec nproc]}
  variable jobs [expr {$ncpu > 2 ? $ncpu - 1 : 1}]
  variable sim ngspice
  variable corners_all {tt ff ss sf fs}
  variable corner_on
  foreach c {tt ff ss} { set corner_on($c) 1 }
  foreach c {sf fs} { set corner_on($c) 0 }
  variable temps "-40 27 125"
  variable params ""
  variable mc_runs 100
  variable mc_avt 5
  variable mc_abeta 1
  variable mc_seed 1
  variable mc_corner tt
  variable mc_temp 27
  variable mc_devices {}
  variable tran_stress 1
  variable auto_bias 0
  variable bias_dir ""
  variable last_out ""
  variable last_kind ""
  variable proc_fh ""
  variable status "Ready"
  variable last_sel "-"
  variable w ""
  array set bias {}
}

# ---------------------------------------------------------------------------
# helpers

proc simkit::top_sch {} { return [xschem get schname 0] }

proc simkit::netlist_path {} {
  global netlist_dir
  return [file join $netlist_dir [file rootname [file tail [top_sch]]].spice]
}

# Write the testbench netlist; returns its path. At a lower level the top
# schematic is netlisted from its file by a second xschem, so save first.
proc simkit::make_netlist {} {
  global netlist_dir
  file mkdir $netlist_dir
  if {[xschem get currsch] == 0} {
    xschem netlist
  } else {
    if {[xschem get modified]} {
      if {[tk_messageBox -type okcancel -icon question -parent [xschem get topwindow] \
          -message "Save the changes in this cell first? The testbench is netlisted from the saved files."] ne "ok"} {
        return ""
      }
      xschem save
    }
    set top [top_sch]
    set here [pwd]
    cd [file dirname $top]
    set rc [catch {exec xschem -n -s -q -x -o $netlist_dir $top < /dev/null} msg]
    cd $here
  }
  set n [netlist_path]
  if {![file exists $n]} {
    tk_messageBox -icon error -parent [xschem get topwindow] -message "No netlist at $n"
    return ""
  }
  return $n
}

proc simkit::log {text {tag {}}} {
  variable w
  if {$w eq "" || ![winfo exists $w.nb.runs.log]} { puts $text; return }
  set t $w.nb.runs.log
  $t configure -state normal
  $t insert end "$text\n" $tag
  $t see end
  $t configure -state disabled
}

proc simkit::set_status {text} {
  variable status
  set status $text
}

# Run simkit.py with ARGS; DONE is called as {*}$done OUTDIR OK when it ends.
proc simkit::spawn {title argv done} {
  variable py
  variable dir
  variable proc_fh
  variable w
  if {$proc_fh ne ""} {
    tk_messageBox -icon info -parent [xschem get topwindow] -message "SimKit is still running a job. Stop it first."
    return
  }
  set cmd [list $py -u [file join $dir simkit.py] {*}$argv]
  log "\n\$ [join $cmd { }]" cmd
  if {[catch {open "|$cmd 2>@1" r} fh]} {
    log $fh err
    return
  }
  fconfigure $fh -blocking 0 -buffering line
  set proc_fh $fh
  set ::simkit::outdir ""
  set_status "Running: $title"
  if {$w ne ""} { $w.top.stop configure -state normal; $w.nb select $w.nb.runs }
  fileevent $fh readable [list simkit::on_output $fh $title $done]
}

proc simkit::on_output {fh title done} {
  variable proc_fh
  variable w
  while {[gets $fh line] >= 0} {
    set tag {}
    if {[regexp {FAILED|Error|error:} $line]} { set tag err }
    if {[regexp {^simkit: done (.*)$} $line -> out]} { set ::simkit::outdir $out; set tag ok }
    log $line $tag
  }
  if {[eof $fh]} {
    fconfigure $fh -blocking 1
    set ok [expr {![catch {close $fh}]}]
    set proc_fh ""
    if {$w ne ""} { $w.top.stop configure -state disabled }
    set_status "[expr {$ok ? {Done} : {Finished with problems}}]: $title"
    if {[catch {{*}$done $::simkit::outdir $ok} err]} { log "SimKit: $err" err }
  }
}

proc simkit::stop {} {
  variable proc_fh
  if {$proc_fh eq ""} return
  foreach p [pid $proc_fh] { catch {exec pkill -TERM -P $p}; catch {exec kill $p} }
  log "stopped" err
}

proc simkit::read_file {f} {
  if {![file exists $f]} { return "" }
  set fh [open $f r]
  set t [read $fh]
  close $fh
  return $t
}

# ---------------------------------------------------------------------------
# actions

proc simkit::run_sim {} {
  variable sim
  set n [make_netlist]; if {$n eq ""} return
  spawn "simulation" [list run $n --sim $sim] simkit::after_run
}

proc simkit::after_run {out ok} {
  variable last_out; variable last_kind
  if {$out eq ""} return
  set last_out $out; set last_kind run
  show_report "Simulation" [read_file $out/summary.txt]
  load_results $out
  set raws [lsearch -all -inline -not [glob -nocomplain $out/nominal/*.raw] */op.raw]
  if {[llength $raws]} { load_waves [lindex $raws 0] }
  waves_set_source $out
  show_view waves
}

proc simkit::bias_run {} {
  variable tran_stress
  set n [make_netlist]; if {$n eq ""} return
  set a [list bias $n]
  if {$tran_stress} { lappend a --tran }
  spawn "bias / saturation / stress" $a simkit::after_bias
}

proc simkit::after_bias {out ok} {
  variable bias_dir
  variable bias
  if {$out eq "" || ![file exists $out/bias.tcl]} return
  set bias_dir $out
  array unset bias
  namespace eval :: [list source $out/bias.tcl]
  show_report "Saturation and stress" "[read_file $out/saturation.txt]\n[read_file $out/stress.txt]"
  annotate $out/op/op.raw
  set ::simkit::last_sel "-"
  refresh_cards
  if {$::simkit::w ne ""} { $::simkit::w.nb select $::simkit::w.nb.dev }
}

proc simkit::annotate {raw} {
  if {![file exists $raw]} { log "no operating point file $raw" err; return }
  set ::show_hidden_texts 1
  xschem annotate_op $raw
  xschem redraw
  log "annotated operating point from $raw" ok
}

proc simkit::annotate_now {} {
  variable sim
  set n [make_netlist]; if {$n eq ""} return
  spawn "operating point" [list op $n] {apply {{out ok} {
    if {$out ne ""} { simkit::annotate $out/op/op.raw }
  }}}
}

proc simkit::clear_annotation {} {
  set ::show_hidden_texts 0
  catch {xschem raw_clear}
  xschem redraw
}

proc simkit::load_waves {raw {type tran}} {
  if {![file exists $raw]} return
  if {[catch {xschem raw_read $raw $type} e]} { log "could not load $raw: $e" err; return }
  xschem redraw
  log "loaded waves $raw ($type)" ok
}

proc simkit::sweep_dialog {} {
  variable corners_all
  set d .simkit_sweep
  destroy $d
  toplevel $d
  wm title $d "SimKit: corners and temperatures"
  ttk::labelframe $d.c -text "Process corners"
  foreach c $corners_all {
    ttk::checkbutton $d.c.$c -text $c -variable simkit::corner_on($c)
    pack $d.c.$c -side left -padx 4
  }
  pack $d.c -fill x -padx 8 -pady 4
  foreach {k label} {temps "Temperatures (C)" params "Parameters (name=v1,v2; ...)" jobs "Parallel runs"} {
    ttk::frame $d.$k
    ttk::label $d.$k.l -text $label -width 26
    ttk::entry $d.$k.e -textvariable simkit::$k -width 30
    pack $d.$k.l $d.$k.e -side left
    pack $d.$k -fill x -padx 8 -pady 2
  }
  ttk::frame $d.s
  ttk::label $d.s.l -text "Simulator" -width 26
  ttk::combobox $d.s.c -values {ngspice xyce} -textvariable simkit::sim -width 10 -state readonly
  pack $d.s.l $d.s.c -side left
  pack $d.s -fill x -padx 8 -pady 2
  ttk::frame $d.b
  ttk::button $d.b.ok -text "Run" -command {destroy .simkit_sweep; simkit::sweep_run}
  ttk::button $d.b.no -text "Cancel" -command {destroy .simkit_sweep}
  pack $d.b.no $d.b.ok -side right -padx 4
  pack $d.b -fill x -padx 8 -pady 8
}

proc simkit::sweep_run {} {
  variable corners_all; variable corner_on; variable temps; variable params; variable jobs; variable sim
  set n [make_netlist]; if {$n eq ""} return
  set cs {}
  foreach c $corners_all { if {$corner_on($c)} { lappend cs $c } }
  set a [list sweep $n --sim $sim -j $jobs]
  if {[llength $cs]} { lappend a --corners=[join $cs ,] }
  if {[string trim $temps] ne ""} { lappend a --temps=[join [regexp -all -inline {[^\s,]+} $temps] ,] }
  foreach p [split $params ";"] {
    set p [string trim $p]
    if {$p ne ""} { lappend a --param=[string map {" " ""} $p] }
  }
  spawn "corner sweep" $a [list simkit::after_multi sweep]
}

proc simkit::after_multi {kind out ok} {
  variable last_out; variable last_kind
  if {$out eq ""} return
  set last_out $out; set last_kind $kind
  show_report [expr {$kind eq "mc" ? "Monte Carlo" : "Corner sweep"}] [read_file $out/summary.txt]
  load_results $out
  set all [glob -nocomplain $out/all_*.raw]
  if {[llength $all]} { load_waves [lindex $all 0] }
  waves_set_source $out
  show_view waves
}

# Devices for Monte Carlo: the selected transistors (from the bias data when it
# is loaded, so a selected subcircuit instance adds every transistor in it).
proc simkit::selected_devices {} {
  set out {}
  set rows [selected_bias_rows]
  if {[llength $rows]} {
    foreach r $rows {
      set spec "[dict get $r cell]/[dict get $r name]"
      if {[lsearch -exact $out $spec] < 0} { lappend out $spec }
    }
    return $out
  }
  set cell ""
  if {[xschem get currsch] > 0} { set cell [file rootname [file tail [xschem get current_name]]] }
  foreach i [xschem selected_set] {
    set sym [xschem getprop instance $i cell::name]
    if {[regexp -nocase {fet|mos} $sym]} { lappend out "$cell/$i" }
  }
  return $out
}

proc simkit::mc_add {} {
  variable mc_devices
  set new [selected_devices]
  if {![llength $new]} {
    tk_messageBox -icon info -parent [xschem get topwindow] -message \
      "Select one or more transistors (or a subcircuit instance, after Bias has run) first."
    return
  }
  foreach d $new { if {[lsearch -exact $mc_devices $d] < 0} { lappend mc_devices $d } }
  update_mc_label
}

proc simkit::mc_clear {} { set ::simkit::mc_devices {}; update_mc_label }

proc simkit::update_mc_label {} {
  variable w; variable mc_devices
  if {$w eq ""} return
  set t [expr {[llength $mc_devices] ? [join $mc_devices {, }] : "none (select transistors, then Add)"}]
  $w.nb.dev.mc.l configure -text "Monte Carlo devices: $t"
}

proc simkit::mc_dialog {} {
  variable mc_devices
  if {![llength $mc_devices]} { mc_add }
  if {![llength $mc_devices]} return
  set d .simkit_mc
  destroy $d
  toplevel $d
  wm title $d "SimKit: Monte Carlo mismatch"
  ttk::label $d.dev -text "Devices: [join $mc_devices {, }]" -wraplength 420
  pack $d.dev -fill x -padx 8 -pady 6
  foreach {k label} {mc_runs "Runs" jobs "Parallel runs" mc_avt "AVT (mV*um)" mc_abeta "Abeta (%*um)" \
                     mc_seed "Seed" mc_corner "Corner" mc_temp "Temperature (C)"} {
    ttk::frame $d.$k
    ttk::label $d.$k.l -text $label -width 20
    ttk::entry $d.$k.e -textvariable simkit::$k -width 12
    pack $d.$k.l $d.$k.e -side left
    pack $d.$k -fill x -padx 8 -pady 2
  }
  ttk::label $d.note -wraplength 420 -foreground gray30 -text \
    "Each device gets a Gaussian Vth shift (series gate source) and current-factor change (W scale) with Pelgrom sigmas AVT/sqrt(WLm) and Abeta/sqrt(WLm). A device inside a subcircuit varies the same way in every instance of that subcircuit."
  pack $d.note -fill x -padx 8 -pady 4
  ttk::frame $d.b
  ttk::button $d.b.ok -text "Run" -command {destroy .simkit_mc; simkit::mc_run}
  ttk::button $d.b.no -text "Cancel" -command {destroy .simkit_mc}
  pack $d.b.no $d.b.ok -side right -padx 4
  pack $d.b -fill x -padx 8 -pady 8
}

proc simkit::mc_run {} {
  variable mc_devices; variable mc_runs; variable jobs; variable mc_avt; variable mc_abeta
  variable mc_seed; variable mc_corner; variable mc_temp; variable sim
  set n [make_netlist]; if {$n eq ""} return
  set a [list mc $n --sim $sim -n $mc_runs -j $jobs --avt $mc_avt --abeta $mc_abeta --seed $mc_seed --first-nominal]
  foreach d $mc_devices { lappend a --device=$d }
  if {[string trim $mc_corner] ne ""} { lappend a --corner $mc_corner }
  if {[string trim $mc_temp] ne ""} { lappend a --temp=$mc_temp }
  spawn "Monte Carlo ($mc_runs runs)" $a [list simkit::after_multi mc]
}

# The cell for DRC / LVS / layout: a selected instance's schematic, otherwise
# the schematic shown.
proc simkit::target_sch {} {
  set sel [xschem selected_set]
  if {[llength $sel] == 1} {
    set sym [xschem getprop instance [lindex $sel 0] cell::name]
    if {![catch {abs_sym_path $sym .sch} sch] && [file exists $sch]} { return $sch }
  }
  return [xschem get schname]
}

proc simkit::drc_run {} {
  set sch [target_sch]
  spawn "DRC [file rootname [file tail $sch]]" [list drc $sch] {apply {{out ok} {
    if {$out ne ""} { simkit::show_report "DRC" [simkit::read_file $out/drc.txt] }
  }}}
}

proc simkit::lvs_run {} {
  set sch [target_sch]
  if {[xschem get modified]} { xschem save }
  spawn "LVS [file rootname [file tail $sch]]" [list lvs $sch] {apply {{out ok} {
    if {$out ne ""} { simkit::show_report "LVS" [simkit::read_file $out/lvs.txt] }
  }}}
}

namespace eval simkit {
  variable pex_mode c
  variable pex_need_lvs 1
}

proc simkit::postlayout_dialog {} {
  set sch [target_sch]
  set top [top_sch]
  if {$sch eq $top} {
    tk_messageBox -icon info -parent [xschem get topwindow] -message \
      "Select the cell instance in the testbench (or descend into the cell) first: SimKit extracts that cell's layout and simulates it in this testbench."
    return
  }
  set d .simkit_pl
  destroy $d
  toplevel $d
  wm title $d "SimKit: post-layout"
  ttk::label $d.t -wraplength 440 -justify left -text \
    "Cell: [file rootname [file tail $sch]]\nTestbench: [file tail $top]\n\n1. LVS of the layout against the schematic\n2. Magic parasitic extraction\n3. The testbench simulated twice, in parallel: with the schematic of the cell and with its extracted view\n4. Measurements side by side; waves of both runs overlaid (Runs tab)"
  pack $d.t -fill x -padx 8 -pady 6
  ttk::labelframe $d.m -text "Extraction"
  ttk::radiobutton $d.m.c -text "C (capacitances)" -variable simkit::pex_mode -value c
  ttk::radiobutton $d.m.rc -text "RC (resistances too)" -variable simkit::pex_mode -value rc
  pack $d.m.c $d.m.rc -side left -padx 6
  pack $d.m -fill x -padx 8 -pady 4
  ttk::checkbutton $d.lvs -text "Stop if LVS does not match" -variable simkit::pex_need_lvs
  pack $d.lvs -anchor w -padx 8
  ttk::frame $d.b
  ttk::button $d.b.ok -text "Run" -command [list apply {{sch} {destroy .simkit_pl; simkit::postlayout_run $sch}} $sch]
  ttk::button $d.b.no -text "Cancel" -command {destroy .simkit_pl}
  pack $d.b.no $d.b.ok -side right -padx 4
  pack $d.b -fill x -padx 8 -pady 8
}

proc simkit::postlayout_run {sch} {
  variable pex_mode; variable pex_need_lvs; variable sim
  if {[xschem get modified]} { xschem save }
  set n [make_netlist]; if {$n eq ""} return
  set a [list postlayout $sch --tb $n --mode $pex_mode --sim $sim]
  if {!$pex_need_lvs} { lappend a --force }
  spawn "post-layout [file rootname [file tail $sch]] ([string toupper $pex_mode])" $a {apply {{out ok} {
    if {$out eq ""} return
    set ::simkit::last_out $out
    set lvs [simkit::read_file [file dirname $out]/lvs/lvs.txt]
    simkit::show_report "Post-layout" "$lvs\n[simkit::read_file $out/compare.txt]"
    simkit::load_results $out
    simkit::run_overlay
    simkit::waves_set_source $out
    simkit::show_view waves
  }}}
}

proc simkit::layout_open {tool} {
  variable py; variable dir
  set sch [target_sch]
  if {[catch {exec $py [file join $dir simkit.py] layout $sch} lay]} {
    tk_messageBox -icon info -parent [xschem get topwindow] -message $lay
    return
  }
  set tech $::env(PDK_ROOT)/$::env(PDK)/libs.tech
  if {$tool eq "magic"} {
    set cell [lindex [split [file tail $lay] .] 0]
    set cmd [list magic -d XR -rcfile $tech/magic/$::env(PDK).magicrc]
    if {[file extension $lay] eq ".mag"} { lappend cmd $cell } else { lappend cmd -T $::env(PDK) }
    set here [pwd]; cd [file dirname $lay]
    exec {*}$cmd &
    cd $here
    if {[file extension $lay] ne ".mag"} { log "In Magic: gds read $lay" }
  } else {
    if {[file extension $lay] eq ".mag"} {
      tk_messageBox -icon info -parent [xschem get topwindow] -message \
        "$lay is a Magic layout; KLayout reads GDS/OASIS. Use 'Layout in Magic', or write a GDS from Magic (gds write)."
      return
    }
    exec klayout -e -nn $tech/klayout/tech/$::env(PDK).lyt -l $tech/klayout/tech/$::env(PDK).lyp $lay &
  }
  log "opened $lay in $tool" ok
}

# ---------------------------------------------------------------------------
# results table (sweep / MC runs)

proc simkit::load_results {out} {
  variable w
  if {$w eq ""} return
  set tv $w.nb.runs.tv
  $tv delete [$tv children {}]
  set csv [read_file $out/results.csv]
  set lines [split [string trim $csv] "\n"]
  if {![llength $lines]} return
  set head [split [lindex $lines 0] ,]
  set cols [lrange $head 1 end-1]   ;# drop run (tree column) and dir
  $tv configure -columns $cols
  $tv heading #0 -text run
  $tv column #0 -width 110 -stretch 0
  foreach c $cols {
    $tv heading $c -text $c
    $tv column $c -width [expr {max([string length $c] * 8 + 16, 84)}] -stretch 0
  }
  foreach l [lrange $lines 1 end] {
    set f [split $l ,]
    $tv insert {} end -id [lindex $f end] -text [lindex $f 0] -values [lrange $f 1 end-1]
  }
}

proc simkit::run_selected {} {
  variable w
  set sel [$w.nb.runs.tv selection]
  if {![llength $sel]} { tk_messageBox -parent [xschem get topwindow] -message "Pick a run in the table."; return "" }
  return [lindex $sel 0]
}

proc simkit::run_annotate {} {
  set d [run_selected]; if {$d eq ""} return
  annotate $d/op.raw
}

proc simkit::run_waves {} {
  set d [run_selected]; if {$d eq ""} return
  set raws [lsearch -all -inline -not [glob -nocomplain $d/*.raw] */op.raw]
  if {[llength $raws]} { load_waves [lindex $raws 0] }
}

proc simkit::run_overlay {} {
  variable last_out
  set all [glob -nocomplain $last_out/all_*.raw]
  if {[llength $all]} { load_waves [lindex $all 0] } else { log "no joined raw file in $last_out" err }
}

# ---------------------------------------------------------------------------
# reports tab

proc simkit::show_report {title text} {
  variable w
  if {$w eq ""} { puts $text; return }
  set t $w.nb.rep.t
  $t configure -state normal
  $t insert end "\n=== $title ===\n" head
  foreach line [split $text "\n"] {
    set tag {}
    if {[regexp {OVER|MISMATCH|FAILED|not saturated} $line]} { set tag bad } \
    elseif {[regexp {warn|<- edge} $line]} { set tag warn } \
    elseif {[regexp {MATCH|0 error\(s\)| ok$} $line]} { set tag good }
    $t insert end "$line\n" $tag
  }
  $t see end
  $t configure -state disabled
  $w.nb select $w.nb.rep
}

# ---------------------------------------------------------------------------
# device cards

# Bias rows (dicts) for the current selection. A selected transistor matches
# itself; a selected subcircuit instance matches every transistor inside it.
proc simkit::selected_bias_rows {} {
  variable bias
  if {![array size bias]} { return {} }
  set path [string tolower [string range [xschem get sch_path] 1 end]]
  set rows {}
  foreach i [xschem selected_set] {
    set n [string tolower $i]
    set hit 0
    foreach k [list $path$n ${path}x$n ${path}m$n] {
      if {[info exists bias($k)]} { lappend rows $bias($k); set hit 1; break }
    }
    if {!$hit} {
      foreach k [lsort [array names bias $path$n.*]] { lappend rows $bias($k) }
    }
  }
  return $rows
}

proc simkit::poll {} {
  variable w
  variable last_sel
  if {$w eq "" || ![winfo exists $w]} return
  if {![catch {list [xschem get sch_path] [xschem selected_set]} sel] && $sel ne $last_sel} {
    set last_sel $sel
    refresh_cards
  }
  after 400 simkit::poll
}

proc simkit::fmt {v {unit ""}} {
  if {$v eq "" || ![string is double -strict $v]} { return "-" }
  set a [expr {abs($v)}]
  foreach {f p} {1e9 G 1e6 M 1e3 k 1 "" 1e-3 m 1e-6 u 1e-9 n 1e-12 p 1e-15 f} {
    if {$a >= $f} { return "[format %.3g [expr {$v / $f}]]$p$unit" }
  }
  return "[format %.3g $v]$unit"
}

proc simkit::num {v {d 3}} {
  if {$v eq "" || ![string is double -strict $v]} { return "-" }
  return [format "%.${d}f" $v]
}

proc simkit::refresh_cards {} {
  variable w
  variable bias
  variable bias_dir
  if {$w eq ""} return
  set t $w.nb.dev.t
  $t configure -state normal
  $t delete 1.0 end
  if {![array size bias]} {
    $t insert end "No bias data yet.\n\n" head
    $t insert end "Press Bias to run an operating point (and a transient for stress).\nThen select transistors, or a subcircuit instance, to see their cards here.\nInside a subcircuit (descend with e), its own transistors are selectable too.\n"
    $t configure -state disabled
    return
  }
  set rows [selected_bias_rows]
  if {![llength $rows]} {
    summary_card $t
  } else {
    foreach r $rows { card $t $r }
  }
  $t configure -state disabled
}

proc simkit::summary_card {t} {
  variable bias
  variable bias_dir
  array set n {saturation 0 triode 0 off 0 subthreshold 0 unknown 0}
  set flagged {}
  set stressed {}
  foreach k [lsort [array names bias]] {
    set r $bias($k)
    set reg [expr {[dict exists $r region] ? [dict get $r region] : "unknown"}]
    incr n($reg)
    if {$reg ne "saturation"} { lappend flagged "$k ($reg)" }
    foreach s {stress_status stress_tran_status} {
      if {[dict exists $r $s] && [dict get $r $s] in {OVER warn}} {
        lappend stressed "$k [dict get $r $s] ([dict get $r [string map {status worst} $s]])"
        break
      }
    }
  }
  $t insert end "All transistors ([array size bias])\n" head
  $t insert end "from $bias_dir\n\n" dim
  foreach reg {saturation triode subthreshold off unknown} {
    if {$n($reg)} { $t insert end [format "  %-13s %3d\n" $reg $n($reg)] $reg }
  }
  $t insert end "\nNot in saturation\n" sub
  if {![llength $flagged]} { $t insert end "  none\n" saturation }
  foreach f $flagged { $t insert end "  $f\n" triode }
  $t insert end "\nVoltage stress (>= 90% of rating)\n" sub
  if {![llength $stressed]} { $t insert end "  none\n" good }
  foreach f $stressed { $t insert end "  $f\n" [expr {[string match *OVER* $f] ? "bad" : "warn"}] }
  $t insert end "\nSelect a transistor or an instance for its card.\n" dim
}

proc simkit::card {t r} {
  set g [list apply {{r k} { expr {[dict exists $r $k] ? [dict get $r $k] : ""} }}]
  set reg [{*}$g $r region]
  $t insert end "[{*}$g $r path]" head
  $t insert end "   [string toupper [{*}$g $r type]]\n" dim
  $t insert end "[{*}$g $r model]\n" dim
  $t insert end "W [{*}$g $r w]  L [{*}$g $r l]  nf [{*}$g $r nf]  m [{*}$g $r mult]\n"
  lassign [{*}$g $r nets] nd ng ns nb
  $t insert end "d=$nd  g=$ng  s=$ns  b=$nb\n" dim
  if {[{*}$g $r error] ne ""} { $t insert end "[{*}$g $r error]\n\n" bad; return }
  $t insert end " [string toupper $reg] " "badge_$reg"
  set m [{*}$g $r sat_margin]
  if {$m ne ""} {
    $t insert end "  Vds-Vdsat [num $m] V" [expr {$reg eq "saturation" && $m >= 0.1 ? "saturation" : "triode"}]
  }
  if {[{*}$g $r reversed] eq "1"} { $t insert end "  (D/S reversed)" dim }
  $t insert end "\n"
  $t insert end [format "Id %-10s gm %-10s gds %-10s\n" [fmt [{*}$g $r id] A] [fmt [{*}$g $r gm] S] [fmt [{*}$g $r gds] S]]
  $t insert end [format "gm/Id %-7s gm/gds %-7s Cgg %s\n" [num [{*}$g $r gm_id] 1] [num [{*}$g $r gain] 1] [fmt [{*}$g $r cgg] F]]
  $t insert end [format "Vgs %-7s Vth %-7s Vov %s\n" [num [{*}$g $r vgs]] [num [{*}$g $r vth]] [num [{*}$g $r vov]]]
  $t insert end [format "Vds %-7s Vdsat %-5s Vbs %s\n" [num [{*}$g $r vds]] [num [{*}$g $r vdsat]] [num [{*}$g $r vbs]]]
  set lg [{*}$g $r lim_gate]; set ld [{*}$g $r lim_drain]; set lb [{*}$g $r lim_bulk]
  foreach {pre label} {stress "Stress (OP)" stress_tran "Stress (tran max)"} {
    set st [{*}$g $r ${pre}_status]
    if {$st eq ""} continue
    $t insert end "$label  "
    $t insert end " $st " [expr {$st eq "OVER" ? "badge_bad" : ($st eq "warn" ? "badge_warn" : "badge_good")}]
    if {[{*}$g $r ${pre}_worst] ne ""} { $t insert end "  worst [{*}$g $r ${pre}_worst]" }
    $t insert end "\n"
    $t insert end [format "  |Vgs| %s/%s  |Vgd| %s/%s\n  |Vds| %s/%s  |Vbd| %s/%s\n" \
      [num [{*}$g $r ${pre}_vgs] 2] $lg [num [{*}$g $r ${pre}_vgd] 2] $lg \
      [num [{*}$g $r ${pre}_vds] 2] $ld [num [{*}$g $r ${pre}_vbd] 2] $lb] dim
  }
  $t insert end "\n"
}

# ---------------------------------------------------------------------------
# panel and menu

proc simkit::panel {} {
  variable w
  set top [xschem get top_path]
  set w $top.simkit
  if {[winfo exists $w]} {
    if {[winfo ismapped $w]} { pack forget $w } else { pack $w -side right -fill y -before $top.sktabs }
    return
  }
  frame $w -width 430 -borderwidth 1 -relief sunken
  pack propagate $w 0
  pack $w -side right -fill y -before $top.drw

  frame $w.top
  label $w.top.title -text "SimKit" -font {TkDefaultFont 11 bold}
  label $w.top.status -textvariable simkit::status -anchor w -foreground gray30
  button $w.top.stop -text Stop -command simkit::stop -state disabled -padx 4 -pady 0
  pack $w.top.title -side left -padx 4
  pack $w.top.stop -side right -padx 2
  pack $w.top.status -side left -fill x -expand 1
  pack $w.top -fill x

  frame $w.bar
  set i 0
  foreach {txt cmd} {
    Simulate simkit::run_sim  Bias simkit::bias_run  Annotate simkit::annotate_now
    Corners simkit::sweep_dialog  "Monte Carlo" simkit::mc_dialog  DRC simkit::drc_run
    LVS simkit::lvs_run  "Post-layout" simkit::postlayout_dialog  "Clear annot." simkit::clear_annotation
  } {
    button $w.bar.b$i -text $txt -command $cmd -padx 2 -pady 1
    grid $w.bar.b$i -row [expr {$i / 3}] -column [expr {$i % 3}] -sticky ew -padx 1 -pady 1
    incr i
  }
  grid columnconfigure $w.bar {0 1 2} -weight 1
  pack $w.bar -fill x -padx 2

  frame $w.opt
  checkbutton $w.opt.tr -text "Stress over transient" -variable simkit::tran_stress
  label $w.opt.jl -text "  jobs"
  entry $w.opt.j -textvariable simkit::jobs -width 3
  pack $w.opt.tr $w.opt.jl $w.opt.j -side left
  pack $w.opt -fill x -padx 2

  ttk::notebook $w.nb
  pack $w.nb -fill both -expand 1

  # Devices
  frame $w.nb.dev
  frame $w.nb.dev.mc
  label $w.nb.dev.mc.l -anchor w -justify left -wraplength 300
  button $w.nb.dev.mc.add -text "Add to MC" -command simkit::mc_add -padx 2 -pady 0
  button $w.nb.dev.mc.clr -text Clear -command simkit::mc_clear -padx 2 -pady 0
  pack $w.nb.dev.mc.clr $w.nb.dev.mc.add -side right
  pack $w.nb.dev.mc.l -side left -fill x -expand 1
  pack $w.nb.dev.mc -fill x
  text $w.nb.dev.t -wrap word -font TkFixedFont -yscrollcommand [list $w.nb.dev.s set] -padx 6 -pady 4 -cursor arrow
  scrollbar $w.nb.dev.s -command [list $w.nb.dev.t yview]
  pack $w.nb.dev.s -side right -fill y
  pack $w.nb.dev.t -fill both -expand 1
  $w.nb add $w.nb.dev -text Devices

  # Reports
  frame $w.nb.rep
  text $w.nb.rep.t -wrap none -font TkFixedFont -yscrollcommand [list $w.nb.rep.s set] -xscrollcommand [list $w.nb.rep.x set]
  scrollbar $w.nb.rep.s -command [list $w.nb.rep.t yview]
  scrollbar $w.nb.rep.x -orient horizontal -command [list $w.nb.rep.t xview]
  button $w.nb.rep.clr -text Clear -pady 0 -command {
    $simkit::w.nb.rep.t configure -state normal; $simkit::w.nb.rep.t delete 1.0 end; $simkit::w.nb.rep.t configure -state disabled
  }
  pack $w.nb.rep.clr -side bottom -anchor e
  pack $w.nb.rep.x -side bottom -fill x
  pack $w.nb.rep.s -side right -fill y
  pack $w.nb.rep.t -fill both -expand 1
  $w.nb add $w.nb.rep -text Reports

  # Runs
  frame $w.nb.runs
  ttk::treeview $w.nb.runs.tv -height 8 -xscrollcommand [list $w.nb.runs.tx set]
  scrollbar $w.nb.runs.tx -orient horizontal -command [list $w.nb.runs.tv xview]
  frame $w.nb.runs.b
  button $w.nb.runs.b.a -text "Annotate run" -command simkit::run_annotate -padx 2 -pady 0
  button $w.nb.runs.b.w -text "Waves of run" -command simkit::run_waves -padx 2 -pady 0
  button $w.nb.runs.b.o -text "Overlay all" -command simkit::run_overlay -padx 2 -pady 0
  pack $w.nb.runs.b.a $w.nb.runs.b.w $w.nb.runs.b.o -side left -padx 1
  text $w.nb.runs.log -height 10 -wrap char -font TkFixedFont -state disabled -yscrollcommand [list $w.nb.runs.ls set]
  scrollbar $w.nb.runs.ls -command [list $w.nb.runs.log yview]
  pack $w.nb.runs.tv -fill x
  pack $w.nb.runs.tx -fill x
  pack $w.nb.runs.b -fill x -pady 2
  pack $w.nb.runs.ls -side right -fill y
  pack $w.nb.runs.log -fill both -expand 1
  bind $w.nb.runs.tv <Double-1> simkit::run_annotate
  $w.nb add $w.nb.runs -text Runs

  foreach tt [list $w.nb.dev.t $w.nb.rep.t $w.nb.runs.log] {
    $tt tag configure head -font {TkFixedFont 10 bold}
    $tt tag configure sub -font {TkFixedFont 9 bold} -foreground gray20
    $tt tag configure dim -foreground gray40
    $tt tag configure good -foreground darkgreen
    $tt tag configure ok -foreground darkgreen
    $tt tag configure warn -foreground darkorange3
    $tt tag configure bad -foreground red3 -font {TkFixedFont 9 bold}
    $tt tag configure err -foreground red3
    $tt tag configure cmd -foreground blue4
    $tt tag configure saturation -foreground darkgreen
    $tt tag configure triode -foreground darkorange3
    $tt tag configure subthreshold -foreground purple4
    $tt tag configure off -foreground gray45
    $tt tag configure unknown -foreground gray45
    $tt tag configure badge_saturation -background darkgreen -foreground white
    $tt tag configure badge_triode -background darkorange2 -foreground white
    $tt tag configure badge_subthreshold -background purple3 -foreground white
    $tt tag configure badge_off -background gray50 -foreground white
    $tt tag configure badge_unknown -background gray50 -foreground white
    $tt tag configure badge_good -background darkgreen -foreground white
    $tt tag configure badge_warn -background darkorange2 -foreground white
    $tt tag configure badge_bad -background red3 -foreground white
  }
  update_mc_label
  refresh_cards
  after 400 simkit::poll
}

proc simkit::install_menu {} {
  set top [xschem get top_path]
  set m $top.menubar.simkit
  if {[winfo exists $m]} return
  $top.menubar add cascade -label SimKit -menu $m
  ::menu $m -tearoff 0
  $m add command -label "Show / hide panel" -command simkit::panel
  $m add separator
  $m add command -label "Simulate (load waves)" -command simkit::run_sim
  $m add command -label "Bias, saturation and stress report" -command simkit::bias_run
  $m add command -label "Annotate operating point" -command simkit::annotate_now
  $m add command -label "Clear annotation" -command simkit::clear_annotation
  $m add separator
  $m add command -label "Corners and temperatures..." -command simkit::sweep_dialog
  $m add command -label "Add selected to Monte Carlo" -command simkit::mc_add
  $m add command -label "Monte Carlo..." -command simkit::mc_dialog
  $m add separator
  $m add command -label "DRC" -command simkit::drc_run
  $m add command -label "LVS" -command simkit::lvs_run
  $m add command -label "Post-layout: LVS, extract, compare..." -command simkit::postlayout_dialog
  $m add command -label "Layout tab" -command {simkit::show_view layout}
  $m add command -label "Waves tab" -command {simkit::show_view waves}
  $m add command -label "Schematic tab" -command {simkit::show_view schematic}
  $m add command -label "Layout in Magic" -command {simkit::layout_open magic}
  $m add command -label "Layout in KLayout" -command {simkit::layout_open klayout}
  $m add separator
  $m add radiobutton -label "ngspice" -variable simkit::sim -value ngspice
  $m add radiobutton -label "Xyce" -variable simkit::sim -value xyce
}

source [file join $simkit::dir simkit_tabs.tcl]

if {[info exists has_x] && $has_x} {
  simkit::install_menu
  simkit::panel
  simkit::tabs_build
}
