"""Export JLCPCB fabrication + assembly files into tag/fab/.

Run from tag/ with any Python 3 (only calls kicad-cli):
    python tools/make_fab.py

Produces:
  fab/gerbers/*            Gerbers (Protel extensions) + Excellon drill (PTH/NPTH split)
  fab/tag-gerbers.zip      upload this to JLCPCB
  fab/tag-bom-jlc.csv      JLC BOM: Comment, Designator, Footprint, LCSC Part #
  fab/tag-cpl-jlc.csv      JLC CPL: Designator, Mid X, Mid Y, Layer, Rotation
  fab/tag-drc.rpt          DRC report from the same run

The assembly files cover the top-side SMT parts only. BT1 (THT coin holder on
the back) is left out of them on purpose: hand-solder it, or add it to the
order as a THT part (LCSC C5365915). J1/J2 are bare pads with nothing to place.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
PROJ = os.path.join(ROOT, "tag")
PCB = os.path.join(PROJ, "tag.kicad_pcb")
SCH = os.path.join(PROJ, "tag.kicad_sch")
FAB = os.path.join(ROOT, "fab")
GERB = os.path.join(FAB, "gerbers")
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

LAYERS = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.Paste", "B.Paste", "F.Silkscreen", "B.Silkscreen",
          "F.Mask", "B.Mask", "Edge.Cuts"]
NOT_ASSEMBLED = {"BT1"}   # THT, back side: hand-solder or order JLC THT assembly separately


def run(*args):
    r = subprocess.run([CLI, *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"kicad-cli {' '.join(args[:3])} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def main():
    shutil.rmtree(GERB, ignore_errors=True)
    os.makedirs(GERB)

    # 1) DRC gate: refuse to export a board with violations
    rpt = os.path.join(FAB, "tag-drc.rpt")
    run("pcb", "drc", PCB, "--refill-zones", "--save-board", "--schematic-parity", "-o", rpt)
    text = open(rpt, encoding="utf8").read()
    viol = re.findall(r"^\[[a-z_]+\]", text, re.M)
    unconn = re.search(r"Found (\d+) unconnected", text)
    if viol or (unconn and unconn[1] != "0"):
        sys.exit(f"DRC not clean ({len(viol)} violations, {unconn[1] if unconn else '?'} unconnected); see {rpt}")

    # 2) Gerbers + drill
    run("pcb", "export", "gerbers", PCB, "-o", GERB + os.sep, "--layers", ",".join(LAYERS),
        "--subtract-soldermask", "--exclude-value", "--precision", "6")
    run("pcb", "export", "drill", PCB, "-o", GERB + os.sep, "--format", "excellon",
        "--excellon-separate-th", "--excellon-units", "mm", "--excellon-zeros-format", "decimal",
        "--generate-map", "--map-format", "gerberx2")
    zpath = os.path.join(FAB, "tag-gerbers.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(GERB)):
            z.write(os.path.join(GERB, f), f)

    # 3) Component data from the schematic netlist (value, footprint, LCSC)
    net = os.path.join(FAB, "tag.net")
    run("sch", "export", "netlist", SCH, "-o", net)
    t = open(net, encoding="utf8").read()
    os.remove(net)
    comps = {}
    for blk in re.split(r"\n\t\t\(comp\n", t[t.index("(components"):t.index("(libparts")])[1:]:
        ref = re.search(r'\(ref "([^"]+)"', blk)[1]
        fields = dict(re.findall(r'\(field\s*\(name "([^"]+)"\)\s*"([^"]*)"\)', blk))
        comps[ref] = {"value": re.search(r'\(value "([^"]*)"', blk)[1],
                      "footprint": re.search(r'\(footprint "([^"]*)"', blk)[1].split(":")[-1],
                      "lcsc": fields.get("LCSC", "")}
    placed = {r: c for r, c in comps.items() if c["lcsc"] and r not in NOT_ASSEMBLED}

    # 4) Positions (top side, mm) -> JLC CPL
    pos = os.path.join(FAB, "tag-pos.csv")
    run("pcb", "export", "pos", PCB, "-o", pos, "--side", "front", "--format", "csv", "--units", "mm")
    rows = list(csv.DictReader(open(pos, encoding="utf8")))
    os.remove(pos)
    with open(os.path.join(FAB, "tag-cpl-jlc.csv"), "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for r in sorted(rows, key=lambda r: r["Ref"]):
            if r["Ref"] in placed:
                w.writerow([r["Ref"], f'{float(r["PosX"]):.4f}mm', f'{float(r["PosY"]):.4f}mm',
                            "Top", f'{float(r["Rot"]) % 360:.0f}'])
    missing = set(placed) - {r["Ref"] for r in rows}
    if missing:
        sys.exit(f"parts with LCSC numbers missing from the top-side position file: {missing}")

    # 5) JLC BOM, grouped by (value, footprint, LCSC)
    groups = {}
    for ref, c in placed.items():
        groups.setdefault((c["value"], c["footprint"], c["lcsc"]), []).append(ref)
    with open(os.path.join(FAB, "tag-bom-jlc.csv"), "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fp, lcsc), refs in sorted(groups.items(), key=lambda g: g[1][0]):
            w.writerow([val, ",".join(sorted(refs)), fp, lcsc])

    print("fab files in", FAB)
    for f in sorted(os.listdir(FAB)):
        print("  ", f)
    print("gerbers:", ", ".join(sorted(os.listdir(GERB))))


if __name__ == "__main__":
    main()
