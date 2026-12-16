#!/bin/sh
# Full board pipeline: layout -> placed PCB -> route -> checks -> schematic -> fab files.
# Needs KiCad 10, Java and Freerouting (set FREEROUTING=/path/to/freerouting-2.5.0.jar).
set -e
cd "$(dirname "$0")"
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
KCLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
JAVA=${JAVA:-/opt/homebrew/opt/openjdk/bin/java}
FR=${FREEROUTING:?set FREEROUTING to the freerouting-2.5.0.jar path}
quiet() { grep -v "wxApp\|traits\|memory leak" || true; }

python3 layout.py
$KPY gen_pcb.py 2>&1 | quiet
$KPY route.py export 2>&1 | quiet
best=999
for i in 1; do
  rm -f kicad/handheld.ses
  $JAVA -jar "$FR" -de kicad/handheld.dsn -do kicad/handheld.ses -inc GND \
    --router.max_passes=150 --router.automatic_neckdown=false --router.job_timeout=00:09:00 \
    --gui.enabled=false > kicad/freerouting.log 2>&1
  n=$(grep "Auto-routing stage completed" kicad/freerouting.log | grep -o -E "\(([0-9]+) unrouted" | grep -o -E "[0-9]+")
  echo "route attempt $i: $n unrouted in the router (GND included: it comes from the pours; see KiCad's count below)"
  if [ "$n" -lt "$best" ]; then best=$n; cp kicad/handheld.ses kicad/best.ses; fi
  [ "$n" = "0" ] && break
done
mv kicad/best.ses kicad/handheld.ses
$KPY route.py import 2>&1 | quiet
out=$($KPY add_slots.py 2>&1) || { echo "$out" | quiet; exit 1; }; echo "$out" | quiet
python3 cleanup.py
$KPY fix_islands.py 2>&1 | quiet
$KPY silk.py 2>&1 | quiet
python3 gen_sch.py
(cd kicad && $KCLI sch erc -o erc.rpt handheld.kicad_sch | grep Found)
(cd kicad && $KCLI pcb drc --schematic-parity -o drc.rpt handheld.kicad_pcb | grep Found)
python3 make_fab.py
