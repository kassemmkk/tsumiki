# SimKit tabs: Schematic | Layout | Waves in the centre of the xschem window.
# Sourced by simkit.tcl. The Layout and Waves views draw data that simkit.py
# writes as Tcl (view-layout, view-waves).

namespace eval simkit {
  variable view schematic
  variable lay_loaded ""
  variable lay_zoom 1.0
  variable lay_labels 1
  variable wave_source ""
  variable wave_loaded ""
  variable wave_xmin ""
  variable wave_xmax ""
  variable wave_stacked 1
  variable helper_fh ""
  variable palette {#1f77b4 #d62728 #2ca02c #ff7f0e #9467bd #8c564b #e377c2 #17becf #bcbd22 #7f7f7f}
  array set lay {}
  array set wv {}
}

# A second, quiet child process for view data, so a long job does not block it.
proc simkit::helper {argv done} {
  variable py; variable dir; variable helper_fh
  if {$helper_fh ne ""} { catch {close $helper_fh} }
  set cmd [list $py -u [file join $dir simkit.py] {*}$argv]
  if {[catch {open "|$cmd 2>@1" r} fh]} { log $fh err; return }
  fconfigure $fh -blocking 0 -buffering line
  set helper_fh $fh
  set ::simkit::helper_out ""
  fileevent $fh readable [list simkit::helper_output $fh $done]
}

proc simkit::helper_output {fh done} {
  variable helper_fh
  while {[gets $fh line] >= 0} {
    if {[regexp {^simkit: view (.*)$} $line -> f]} { set ::simkit::helper_out $f } \
    elseif {[regexp {error|Error|cannot|no raw|no layout|failed} $line]} { log $line err; set_status $line }
  }
  if {[eof $fh]} {
    fconfigure $fh -blocking 1
    catch {close $fh}
    if {$helper_fh eq $fh} { set helper_fh "" }
    if {$::simkit::helper_out ne ""} {
      if {[catch {{*}$done $::simkit::helper_out} e]} { log "SimKit view: $e" err }
    }
  }
}

proc simkit::view_dir {} {
  global netlist_dir
  set d [file join $netlist_dir simkit_view]
  file mkdir $d
  return $d
}

# ---------------------------------------------------------------------------
# tab bar

proc simkit::tabs_build {} {
  set top [xschem get top_path]
  set b $top.sktabs
  if {[winfo exists $b]} return
  frame $b -borderwidth 0
  foreach {v label} {schematic Schematic layout Layout waves Waves} {
    radiobutton $b.$v -text " $label " -variable simkit::view -value $v -indicatoron 0 \
      -command [list simkit::show_view $v] -padx 10 -pady 2 -selectcolor #cfe3ff -relief flat -offrelief flat
    pack $b.$v -side left -padx 1
  }
  label $b.info -anchor w -foreground gray35
  pack $b.info -side left -padx 8 -fill x -expand 1
  pack $b -side top -fill x -before $top.drw
  layout_build $top.sklayout
  waves_build $top.skwaves
}

proc simkit::show_view {v} {
  variable view
  set top [xschem get top_path]
  set view $v
  foreach w [list $top.drw $top.sklayout $top.skwaves] {
    if {[winfo exists $w] && [winfo manager $w] ne ""} { pack forget $w }
  }
  switch $v {
    schematic {
      pack $top.drw -side right -fill both -expand true
      $top.sktabs.info configure -text [file tail [xschem get schname]]
      focus $top.drw
    }
    layout {
      pack $top.sklayout -side right -fill both -expand true
      layout_ensure
    }
    waves {
      pack $top.skwaves -side right -fill both -expand true
      waves_ensure
    }
  }
}

# ---------------------------------------------------------------------------
# Layout view

proc simkit::layout_build {w} {
  frame $w
  frame $w.bar
  button $w.bar.load -text "Load selected cell" -command {simkit::layout_load 1} -padx 4 -pady 0
  button $w.bar.fit -text Fit -command simkit::layout_fit -padx 4 -pady 0
  button $w.bar.zi -text + -command {simkit::layout_zoom 1.5} -padx 6 -pady 0
  button $w.bar.zo -text - -command {simkit::layout_zoom 0.667} -padx 6 -pady 0
  checkbutton $w.bar.lab -text Labels -variable simkit::lay_labels -command simkit::layout_labels
  button $w.bar.mag -text "Edit in Magic" -command {simkit::layout_open magic} -padx 4 -pady 0
  button $w.bar.kl -text "KLayout" -command {simkit::layout_open klayout} -padx 4 -pady 0
  label $w.bar.pos -anchor e -width 34 -foreground gray30
  pack $w.bar.load $w.bar.fit $w.bar.zi $w.bar.zo $w.bar.lab $w.bar.mag $w.bar.kl -side left -padx 1
  pack $w.bar.pos -side right
  pack $w.bar -fill x

  frame $w.side -width 190
  pack propagate $w.side 0
  canvas $w.side.c -yscrollcommand [list $w.side.s set] -highlightthickness 0 -width 170
  scrollbar $w.side.s -command [list $w.side.c yview]
  frame $w.side.c.f
  $w.side.c create window 0 0 -anchor nw -window $w.side.c.f
  bind $w.side.c.f <Configure> [list apply {{c} { $c configure -scrollregion [$c bbox all] }} $w.side.c]
  pack $w.side.s -side right -fill y
  pack $w.side.c -fill both -expand 1
  pack $w.side -side left -fill y

  canvas $w.c -background black -highlightthickness 0 -cursor crosshair
  pack $w.c -fill both -expand 1
  set c $w.c
  bind $c <ButtonPress-1> {%W scan mark %x %y}
  bind $c <B1-Motion> {%W scan dragto %x %y 1}
  bind $c <ButtonPress-2> {%W scan mark %x %y}
  bind $c <B2-Motion> {%W scan dragto %x %y 1}
  bind $c <Button-4> {simkit::layout_zoom 1.25 %x %y}
  bind $c <Button-5> {simkit::layout_zoom 0.8 %x %y}
  bind $c <MouseWheel> {simkit::layout_zoom [expr {%D > 0 ? 1.25 : 0.8}] %x %y}
  bind $c <Motion> {simkit::layout_motion %x %y}
  bind $c <Key-f> simkit::layout_fit
  bind $c <Enter> {focus %W}
}

proc simkit::layout_ensure {} {
  variable lay_loaded
  set sch [target_sch]
  if {$lay_loaded ne $sch} { layout_load 0 }
}

proc simkit::layout_load {force} {
  variable lay_loaded
  set sch [target_sch]
  set cell [file rootname [file tail $sch]]
  set top [xschem get top_path]
  $top.sktabs.info configure -text "Layout of $cell: loading..."
  set tcl [file join [view_dir] ${cell}_layout.tcl]
  helper [list view-layout $sch --tcl $tcl] [list simkit::layout_show $sch]
}

proc simkit::layout_show {sch tcl} {
  variable lay; variable lay_loaded
  array unset lay
  namespace eval :: [list source $tcl]
  set lay_loaded $sch
  set top [xschem get top_path]
  set w $top.sklayout
  set c $w.c
  $c delete all
  foreach ch [winfo children $w.side.c.f] { destroy $ch }
  set i 0
  foreach l $lay(layers) {
    lassign $l tag name color vis
    set ::simkit::layvis($tag) $vis
    set f $w.side.c.f.l$i
    frame $f
    label $f.sw -background $color -width 2
    checkbutton $f.cb -text [lindex [split $name " "] 0] -variable simkit::layvis($tag) -anchor w \
      -command [list simkit::layout_vis $tag]
    pack $f.sw -side left -padx 2
    pack $f.cb -side left -fill x
    pack $f -fill x
    foreach p $lay(poly,$tag) {
      if {[llength $p] < 6} continue
      set pts {}
      foreach {x y} $p { lappend pts [expr {$x * 100.0}] [expr {-$y * 100.0}] }
      $c create polygon $pts -fill $color -outline $color -stipple gray50 -width 1 -tags [list shape $tag]
    }
    foreach t $lay(text,$tag) {
      lassign $t x y s
      $c create text [expr {$x * 100.0}] [expr {-$y * 100.0}] -text $s -fill white \
        -font {TkDefaultFont 9} -tags [list label lab_$tag]
    }
    if {!$vis} { $c itemconfigure $tag -state hidden; $c itemconfigure lab_$tag -state hidden }
    incr i
  }
  layout_labels
  set ::simkit::lay_zoom 1.0
  after idle simkit::layout_fit
  set extra [expr {[info exists lay(truncated)] ? " (first $lay(truncated) shapes)" : ""}]
  $top.sktabs.info configure -text "Layout: $lay(cell)  [file tail $lay(file)]$extra"
}

proc simkit::layout_vis {tag} {
  set c [xschem get top_path].sklayout.c
  set st [expr {$::simkit::layvis($tag) ? "normal" : "hidden"}]
  $c itemconfigure $tag -state $st
  if {$::simkit::lay_labels} { $c itemconfigure lab_$tag -state $st }
}

proc simkit::layout_labels {} {
  set c [xschem get top_path].sklayout.c
  $c itemconfigure label -state [expr {$::simkit::lay_labels ? "normal" : "hidden"}]
}

proc simkit::layout_fit {} {
  variable lay_zoom
  set c [xschem get top_path].sklayout.c
  set bb [$c bbox shape]
  if {$bb eq ""} return
  lassign $bb x0 y0 x1 y1
  set W [winfo width $c]; set H [winfo height $c]
  if {$W < 10} { set W 800; set H 600 }
  set f [expr {0.92 * min($W / double(max($x1 - $x0, 1)), $H / double(max($y1 - $y0, 1)))}]
  $c scale all 0 0 $f $f
  set lay_zoom [expr {$lay_zoom * $f}]
  lassign [$c bbox shape] x0 y0 x1 y1
  set m 2000
  $c configure -scrollregion [list [expr {$x0 - $m}] [expr {$y0 - $m}] [expr {$x1 + $m}] [expr {$y1 + $m}]]
  $c xview moveto [expr {($m - ($W - ($x1 - $x0)) / 2.0) / double($x1 - $x0 + 2 * $m)}]
  $c yview moveto [expr {($m - ($H - ($y1 - $y0)) / 2.0) / double($y1 - $y0 + 2 * $m)}]
}

proc simkit::layout_zoom {f {x ""} {y ""}} {
  variable lay_zoom
  set c [xschem get top_path].sklayout.c
  if {$x eq ""} { set x [expr {[winfo width $c] / 2}]; set y [expr {[winfo height $c] / 2}] }
  set cx [$c canvasx $x]; set cy [$c canvasy $y]
  $c scale all $cx $cy $f $f
  set lay_zoom [expr {$lay_zoom * $f}]
  set bb [$c bbox shape]
  if {$bb ne ""} {
    lassign $bb x0 y0 x1 y1
    set m [expr {max([winfo width $c], [winfo height $c]) * 2}]
    $c configure -scrollregion [list [expr {$x0 - $m}] [expr {$y0 - $m}] [expr {$x1 + $m}] [expr {$y1 + $m}]]
  }
}

proc simkit::layout_motion {x y} {
  variable lay_zoom; variable lay
  set top [xschem get top_path]
  set c $top.sklayout.c
  if {![info exists lay(layers)]} return
  # canvas -> world: shapes were drawn at 100 units/um then scaled by lay_zoom about moving centres,
  # so measure against a reference: the first shape's bbox and the layout bbox
  set bb [$c bbox shape]
  if {$bb eq ""} return
  lassign $lay(bbox) wx0 wy0 wx1 wy1
  lassign $bb cx0 cy0 cx1 cy1
  set px [$c canvasx $x]; set py [$c canvasy $y]
  set ux [expr {$wx0 + ($px - $cx0) / double(max($cx1 - $cx0, 1)) * ($wx1 - $wx0)}]
  set uy [expr {$wy1 - ($py - $cy0) / double(max($cy1 - $cy0, 1)) * ($wy1 - $wy0)}]
  set under ""
  foreach id [lreverse [$c find overlapping $px $py $px $py]] {
    if {[$c itemcget $id -state] eq "hidden"} continue
    set tg [lindex [$c gettags $id] 1]
    foreach l $lay(layers) { if {[lindex $l 0] eq $tg} { set under [lindex [split [lindex $l 1] " "] 0]; break } }
    if {$under ne ""} break
  }
  $top.sklayout.bar.pos configure -text [format "x %.3f  y %.3f um  %s" $ux $uy $under]
}

# ---------------------------------------------------------------------------
# Waves view

proc simkit::waves_build {w} {
  frame $w
  frame $w.bar
  button $w.bar.open -text "Open raw..." -command simkit::waves_open -padx 4 -pady 0
  button $w.bar.rel -text Reload -command {simkit::waves_load $simkit::wave_source} -padx 4 -pady 0
  button $w.bar.fit -text "Fit X" -command {set simkit::wave_xmin ""; set simkit::wave_xmax ""; simkit::waves_draw} -padx 4 -pady 0
  checkbutton $w.bar.st -text Stacked -variable simkit::wave_stacked -command simkit::waves_draw
  label $w.bar.pos -anchor e -foreground gray30
  pack $w.bar.open $w.bar.rel $w.bar.fit $w.bar.st -side left -padx 1
  pack $w.bar.pos -side right -fill x -expand 1
  pack $w.bar -fill x

  frame $w.side -width 200
  pack propagate $w.side 0
  label $w.side.l1 -text "Signals" -anchor w -font {TkDefaultFont 9 bold}
  listbox $w.side.sig -selectmode extended -exportselection 0 -height 14 -yscrollcommand [list $w.side.ss set]
  scrollbar $w.side.ss -command [list $w.side.sig yview]
  label $w.side.l2 -text "Runs / datasets" -anchor w -font {TkDefaultFont 9 bold}
  listbox $w.side.ds -selectmode extended -exportselection 0 -height 10
  pack $w.side.l1 -fill x
  pack $w.side.sig -fill both -expand 1
  pack $w.side.l2 -fill x
  pack $w.side.ds -fill both -expand 1
  pack $w.side -side left -fill y
  bind $w.side.sig <<ListboxSelect>> simkit::waves_draw
  bind $w.side.ds <<ListboxSelect>> simkit::waves_draw

  canvas $w.c -background white -highlightthickness 0 -cursor crosshair
  pack $w.c -fill both -expand 1
  bind $w.c <Configure> simkit::waves_draw
  bind $w.c <Motion> {simkit::waves_cursor %x %y}
  bind $w.c <ButtonPress-1> {set simkit::zx0 %x; %W delete zoombox}
  bind $w.c <B1-Motion> {%W delete zoombox; %W create rectangle $simkit::zx0 0 %x [winfo height %W] -outline gray40 -dash {4 2} -tags zoombox}
  bind $w.c <ButtonRelease-1> {simkit::waves_zoom $simkit::zx0 %x}
  bind $w.c <Double-1> {set simkit::wave_xmin ""; set simkit::wave_xmax ""; simkit::waves_draw}
}

proc simkit::waves_set_source {src} {
  variable wave_source; variable view
  set wave_source $src
  if {$view eq "waves"} { waves_load $src }
}

proc simkit::waves_ensure {} {
  variable wave_source; variable wave_loaded
  if {$wave_source ne "" && $wave_source ne $wave_loaded} { waves_load $wave_source }
  if {$wave_source eq ""} {
    [xschem get top_path].sktabs.info configure -text "Waves: run a simulation, a sweep, Monte Carlo or post-layout, or Open raw..."
  }
}

proc simkit::waves_open {} {
  global netlist_dir
  set f [tk_getOpenFile -initialdir $netlist_dir -filetypes {{{Raw files} {.raw}} {{All} *}}]
  if {$f ne ""} { waves_set_source $f; waves_load $f }
}

proc simkit::waves_load {src} {
  if {$src eq ""} return
  [xschem get top_path].sktabs.info configure -text "Waves: loading [file tail $src]..."
  set tcl [file join [view_dir] waves.tcl]
  helper [list view-waves $src --tcl $tcl --kind transient] [list simkit::waves_show $src]
}

proc simkit::waves_show {src tcl} {
  variable wv; variable wave_loaded
  array unset wv
  namespace eval :: [list source $tcl]
  if {![llength $wv(datasets)]} {
    # no transient: take whatever plots there are
    helper [list view-waves $src --tcl $tcl] [list simkit::waves_show2 $src]
    return
  }
  waves_show2 $src $tcl
}

proc simkit::waves_show2 {src tcl} {
  variable wv; variable wave_loaded
  array unset wv
  namespace eval :: [list source $tcl]
  set wave_loaded $src
  set w [xschem get top_path].skwaves
  set prev {}
  foreach i [$w.side.sig curselection] { lappend prev [$w.side.sig get $i] }
  $w.side.sig delete 0 end
  foreach s $wv(signals) { $w.side.sig insert end $s }
  $w.side.ds delete 0 end
  foreach d $wv(datasets) { $w.side.ds insert end [lindex $d 1] }
  $w.side.ds selection set 0 end
  set n 0
  foreach s $wv(signals) {
    if {($prev ne "" && $s in $prev) || ($prev eq "" && $n < 2 && ![regexp {^@|#branch|^i\(} $s])} {
      $w.side.sig selection set [lsearch -exact $wv(signals) $s]
      incr n
    }
  }
  set ::simkit::wave_xmin ""; set ::simkit::wave_xmax ""
  [xschem get top_path].sktabs.info configure -text "Waves: [file tail $src]  ([llength $wv(datasets)] dataset(s))"
  waves_draw
}

proc simkit::nice_ticks {lo hi n} {
  if {$hi <= $lo} { return [list $lo] }
  set raw [expr {($hi - $lo) / double($n)}]
  set mag [expr {pow(10, floor(log10($raw)))}]
  foreach m {1 2 5 10} { if {$m * $mag >= $raw} { set step [expr {$m * $mag}]; break } }
  set t [expr {ceil($lo / $step) * $step}]
  set out {}
  while {$t <= $hi + $step * 1e-9} { lappend out $t; set t [expr {$t + $step}] }
  return $out
}

proc simkit::waves_draw {} {
  variable wv; variable palette; variable wave_xmin; variable wave_xmax; variable wave_stacked
  set w [xschem get top_path].skwaves
  set c $w.c
  $c delete all
  if {![info exists wv(datasets)]} return
  set sigs {}
  foreach i [$w.side.sig curselection] { lappend sigs [$w.side.sig get $i] }
  set dss {}
  foreach i [$w.side.ds curselection] { lappend dss [lindex $wv(datasets) $i] }
  if {![llength $sigs] || ![llength $dss]} {
    $c create text 20 20 -anchor nw -text "Pick signals and runs on the left." -fill gray40
    return
  }
  set W [winfo width $c]; set H [winfo height $c]
  if {$W < 50} return
  # x range
  set xlo 1e300; set xhi -1e300
  foreach d $dss {
    set xs $wv([lindex $d 0],x)
    set xlo [expr {min($xlo, [lindex $xs 0])}]; set xhi [expr {max($xhi, [lindex $xs end])}]
  }
  if {$wave_xmin ne ""} { set xlo $wave_xmin; set xhi $wave_xmax }
  if {$xhi <= $xlo} { set xhi [expr {$xlo + 1}] }
  set ::simkit::wave_xr [list $xlo $xhi]
  set L 70; set R 16; set T 22; set B 26
  set groups [expr {$wave_stacked ? [lmap s $sigs {list $s}] : [list $sigs]}]
  set ng [llength $groups]
  set gh [expr {($H - $T - $B) / double($ng)}]
  set ::simkit::wave_geom [list $L $R $T $B $W $H $gh $groups $dss]
  # legend: datasets
  set lx $L
  foreach d $dss {
    set col [lindex $palette [expr {[lsearch $wv(datasets) $d] % [llength $palette]}]]
    if {[llength $dss] > 1} {
      $c create line $lx 10 [expr {$lx + 16}] 10 -fill $col -width 2
      $c create text [expr {$lx + 20}] 10 -anchor w -text [lindex $d 1] -font {TkDefaultFont 8}
      set lx [expr {$lx + 30 + 6 * [string length [lindex $d 1]]}]
      if {$lx > $W - 80} break
    }
  }
  set gi 0
  foreach g $groups {
    set y0 [expr {$T + $gi * $gh + 4}]; set y1 [expr {$T + ($gi + 1) * $gh - 4}]
    set ylo 1e300; set yhi -1e300
    foreach s $g { foreach d $dss {
      set key [lindex $d 0],$s
      if {![info exists wv($key)]} continue
      set xs $wv([lindex $d 0],x)
      set i0 [expr {max(0, [lsearch -sorted -real -bisect $xs $xlo])}]
      set i1 [expr {[lsearch -sorted -real -bisect $xs $xhi] + 1}]
      foreach v [lrange $wv($key) $i0 $i1] { if {$v < $ylo} {set ylo $v}; if {$v > $yhi} {set yhi $v} }
    }}
    if {$ylo > $yhi} { incr gi; continue }
    if {$yhi - $ylo < 1e-15} { set ylo [expr {$ylo - 0.5}]; set yhi [expr {$yhi + 0.5}] }
    set pad [expr {($yhi - $ylo) * 0.06}]
    set ylo [expr {$ylo - $pad}]; set yhi [expr {$yhi + $pad}]
    $c create rectangle $L $y0 [expr {$W - $R}] $y1 -outline gray70
    foreach t [nice_ticks $ylo $yhi [expr {max(2, int(($y1 - $y0) / 40))}]] {
      set py [expr {$y1 - ($t - $ylo) / ($yhi - $ylo) * ($y1 - $y0)}]
      $c create line $L $py [expr {$W - $R}] $py -fill gray92 -tags grid
      $c create text [expr {$L - 4}] $py -anchor e -text [fmt $t] -font {TkDefaultFont 8} -fill gray30
    }
    $c create text [expr {$L + 6}] [expr {$y0 + 4}] -anchor nw -text [join $g ", "] -font {TkDefaultFont 9 bold} -fill gray20
    foreach s $g { foreach d $dss {
      set key [lindex $d 0],$s
      if {![info exists wv($key)]} continue
      set col [lindex $palette [expr {[lsearch $wv(datasets) $d] % [llength $palette]}]]
      if {[llength $dss] == 1} { set col [lindex $palette [expr {[lsearch $g $s] % [llength $palette]}]] }
      set xs $wv([lindex $d 0],x)
      set i0 [expr {max(0, [lsearch -sorted -real -bisect $xs $xlo])}]
      set i1 [expr {min([llength $xs] - 1, [lsearch -sorted -real -bisect $xs $xhi] + 1)}]
      set pts {}
      foreach x [lrange $xs $i0 $i1] v [lrange $wv($key) $i0 $i1] {
        lappend pts [expr {$L + ($x - $xlo) / ($xhi - $xlo) * ($W - $L - $R)}] \
                    [expr {$y1 - ($v - $ylo) / ($yhi - $ylo) * ($y1 - $y0)}]
      }
      if {[llength $pts] >= 4} { $c create line $pts -fill $col -width 1.5 -tags trace }
    }}
    set ::simkit::wave_y($gi) [list $y0 $y1 $ylo $yhi]
    incr gi
  }
  foreach t [nice_ticks $xlo $xhi [expr {max(2, int(($W - $L - $R) / 90))}]] {
    set px [expr {$L + ($t - $xlo) / ($xhi - $xlo) * ($W - $L - $R)}]
    $c create line $px $T $px [expr {$H - $B}] -fill gray92 -tags grid
    $c create text $px [expr {$H - $B + 4}] -anchor n -text [fmt $t] -font {TkDefaultFont 8} -fill gray30
  }
  $c lower grid
  $c raise trace
}

proc simkit::waves_zoom {x0 x1} {
  set c [xschem get top_path].skwaves.c
  $c delete zoombox
  if {abs($x1 - $x0) < 6 || ![info exists ::simkit::wave_geom]} return
  lassign $::simkit::wave_geom L R T B W
  lassign $::simkit::wave_xr xlo xhi
  set a [expr {$xlo + (min($x0, $x1) - $L) / double($W - $L - $R) * ($xhi - $xlo)}]
  set b [expr {$xlo + (max($x0, $x1) - $L) / double($W - $L - $R) * ($xhi - $xlo)}]
  set ::simkit::wave_xmin [expr {max($a, $xlo)}]; set ::simkit::wave_xmax [expr {min($b, $xhi)}]
  waves_draw
}

proc simkit::waves_cursor {x y} {
  variable wv
  set w [xschem get top_path].skwaves
  set c $w.c
  $c delete cursor
  if {![info exists ::simkit::wave_geom]} return
  lassign $::simkit::wave_geom L R T B W H gh groups dss
  if {$x < $L || $x > $W - $R} return
  lassign $::simkit::wave_xr xlo xhi
  set xv [expr {$xlo + ($x - $L) / double($W - $L - $R) * ($xhi - $xlo)}]
  $c create line $x $T $x [expr {$H - $B}] -fill gray50 -dash {2 2} -tags cursor
  set gi [expr {int(($y - $T) / $gh)}]
  set txt "x [fmt $xv]"
  if {$gi >= 0 && $gi < [llength $groups]} {
    foreach s [lindex $groups $gi] { foreach d $dss {
      set key [lindex $d 0],$s
      if {![info exists wv($key)]} continue
      set xs $wv([lindex $d 0],x)
      set i [lsearch -sorted -real -bisect $xs $xv]
      if {$i < 0} { set i 0 }
      set v [lindex $wv($key) $i]
      append txt "   $s" [expr {[llength $dss] > 1 ? "\[[lindex $d 1]\]" : ""}] " [fmt $v]"
    }}
  }
  $w.bar.pos configure -text $txt
}
