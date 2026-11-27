"""Render the three-page submission note from the committed experiment files."""

import argparse
import json
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]
read_json = lambda path: json.loads((ROOT / path).read_text(encoding="utf-8"))
team = read_json("team.json")
summary = read_json("results/summary.json")
trace = read_json("results/demo.json")
stress = read_json("results/stress.json")
repo = team["repository"]

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
args = parser.parse_args()
args.output.parent.mkdir(parents=True, exist_ok=True)
if os.name == "nt":
    font_dir = Path(os.environ["WINDIR"]) / "Fonts"
    for name, file in (("Body", "arial.ttf"), ("Strong", "arialbd.ttf"), ("Display", "georgia.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
else:
    font_dir = Path("/usr/share/fonts/truetype/dejavu")
    for name, file in (("Body", "DejaVuSans.ttf"), ("Strong", "DejaVuSans-Bold.ttf"), ("Display", "DejaVuSerif.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Strong")

W, H = A4
M = 47
SPAN = W - 2 * M
PAPER = HexColor("#FAFAF5")
INK = HexColor("#142C24")
GREEN = HexColor("#126247")
MUTED = HexColor("#425951")
RULE = HexColor("#CDD9D0")
TINT = HexColor("#E7F2E8")
WHITE = HexColor("#FFFFFF")
pdf = canvas.Canvas(str(args.output), pagesize=A4, pageCompression=1)
pdf.setTitle("RowProbe | Physical AI Hackathon concept note")
pdf.setAuthor("Team GitGoing")
pdf.setSubject("Track 1 | IoT in Agriculture")


def box(x, y, w, h, color, radius=0):
    pdf.setFillColor(color)
    if radius:
        pdf.roundRect(x, H-y-h, w, h, radius, fill=1, stroke=0)
    else:
        pdf.rect(x, H-y-h, w, h, fill=1, stroke=0)


def rule(y):
    pdf.setStrokeColor(RULE)
    pdf.line(M, H-y, W-M, H-y)


def label(text, x, y, size=10, font="Strong", color=GREEN, right=False):
    pdf.setFillColor(color)
    pdf.setFont(font, size)
    draw = pdf.drawRightString if right else pdf.drawString
    draw(x, H-y-size, text)


def para(text, y, x=M, w=SPAN, size=10.4, leading=14.7, color=INK, font="Body"):
    style = ParagraphStyle("body", fontName=font, fontSize=size, leading=leading, textColor=color)
    item = Paragraph(text, style)
    _, h = item.wrap(w, 1000)
    item.drawOn(pdf, x, H-y-h)
    return y+h


def heading(text, y):
    label(text, M, y, 15.8, "Strong", INK)
    return y+25


def page(section):
    box(0, 0, W, H, PAPER)
    box(0, 0, W, 7, GREEN)
    label("PHYSICAL AI HACKATHON", M, 28, 8.5)
    label(section, W-M, 28, 8.5, right=True)
    rule(50)


def done(number, bottom):
    if bottom > 775:
        raise RuntimeError(f"Page {number} exceeds its content height: {bottom}")
    rule(790)
    label("ROWPROBE  /  TEAM GITGOING", M, 802, 8.5, color=MUTED)
    label(f"{number} / 3", W-M, 802, 8.5, color=MUTED, right=True)
    pdf.showPage()


def link(text, url):
    return f'<link href="{url}" color="#126247"><u>{text}</u></link>'


def table(y, headings, rows, offsets, cellsize=10, height=24):
    x = [M+k for k in offsets]
    box(M, y, SPAN, height, GREEN, 4)
    for col, value in enumerate(headings):
        label(value, x[col], y+6, 9.4, color=WHITE)
    for index, row in enumerate(rows, start=1):
        yy = y+index*height
        if index % 2:
            box(M, yy, SPAN, height, TINT)
        rule(yy+height)
        for col, value in enumerate(row):
            label(str(value), x[col], yy+6, cellsize, "Strong" if col == 0 else "Body", INK)
    return y+(len(rows)+1)*height


c_singh = link("Singh et al.", "https://doi.org/10.1002/ird.70156")
c_reddit = link("Grower discussion", "https://www.reddit.com/r/Irrigation/comments/1ddm25q/")
c_extension = link("Agriculture Victoria", "https://agriculture.vic.gov.au/farm-management/water/irrigation/drip-irrigation/drip-system-maintenance-and-monitoring")
c_hunter = link("Hunter ACC2", "https://www.hunterirrigation.com/en-metric/support/acc2-flow-alarm-handling")
c_camargo = link("de Camargo et al.", "https://doi.org/10.1007/s00271-013-0423-z")
c_ieee = link("IEEE Access", "https://doi.org/10.1109/ACCESS.2026.3728041")
c_epanet = link("EPA EPANET", "https://www.epa.gov/water-research/epanet")
c_nasa = link("NASA TRL definitions", "https://esto.nasa.gov/trl/")
c_code = link("github.com/anugrahks19/rowprobe", repo)

page("TRACK 1  /  IOT IN AGRICULTURE")
label("RowProbe", M, 64, 48, "Display", INK)
para("Find faulty drip rows when total flow looks normal", 128, size=17.7, leading=22, color=GREEN, font="Strong")
y = para(f'<b>{team["team"]}</b> · {" and ".join(team["members"])}<br/>{c_code}', 160, size=10.9, leading=16)
y = para("In a polyhouse, one drip row can leak while another gets too little water. The main meter can show normal flow because the two changes cancel. RowProbe briefly opens selected combinations of branch valves and uses one shared flow estimate and two pressure readings to locate the affected rows.", y+15, size=11.4, leading=16.6)
box(M, y+13, SPAN, 65, TINT, 6)
label("FIRST DEPLOYMENT", M+14, y+22, 8.8)
para("One small polyhouse or nursery block with four individually valved branches. Inspect the indicated row and repeat its test to confirm whether the repair restored expected flow.", y+39, M+14, SPAN-28, 10.5, 14)
y += 96
y = heading("The maintenance problem", y)
y = para(f"A four-state Indian survey of 501 micro-irrigation adopters and nonadopters found that animal damage to pipes was the most cited concern in open-ended responses, followed by pipe and nozzle clogging. Growers describe opening or flushing laterals and replacing sections when restrictions persist. Extension guidance includes inspection and measuring individual emitter discharge. [{c_singh} · {c_reddit} · {c_extension}]", y)
y = para("The current operator workflow is to check the supply and filter, walk the affected block, sample outlets, repair the suspected issue and verify discharge. RowProbe reduces the search to selected rows and reuses the same measurements after service.", y+8)
y = heading("The technical contribution", y+17)
y = para(f"Hunter ACC2 already runs individual station tests after a qualifying aggregate flow alarm. Research has used pressure and flow to characterize single-lateral clogging and valve probing to locate leaks in urban water networks. RowProbe schedules overlapping valve tests even when total flow is normal, so it can uncover opposite flow deviations on separate branches. [{c_hunter} · {c_camargo} · {c_ieee}]", y)
y = para("<b>Expected impact.</b> Reduce time spent locating and checking repairs. Quantify net water effect, missed faults and installation effort in a field pilot. The frequency of opposing faults in operating farms remains an open question.", y+8)
done(1, y)

page("PERCEIVE  /  DECIDE  /  ACT")
label("One meter, several views", M, 68, 30, "Display", INK)
y = para("The same policy uses an EPANET sensor adapter in simulation and a USB adapter for an ESP32 on the proposed bench.", 112, size=11.6, leading=16.4)
top = y+15
gap = 7
width = (SPAN-3*gap)/4
for idx, (name, brief) in enumerate((
    ("Perceive", "Mass-derived flow and filter-side pressure."),
    ("Decide", "Update the likely faults and rank valve patterns."),
    ("Act", "Change valve states and wait for steady readings."),
    ("Verify", "Retest the repaired row twice within its band."),
)):
    xx = M+idx*(width+gap)
    box(xx, top, width, 68, TINT, 5)
    label(name, xx+10, top+9, 11.4)
    para(brief, top+29, xx+10, width-20, 9.4, 12)
y = heading("Four measurements reveal two faults", top+87)
steps = trace["results"]["adaptive"]["steps"]
base = steps[0]
y = para(f'In the recorded EPANET run (seed {trace["seed"]}), row A has a leak and row C has blocked outlets. The first sensor window reads {base["reading"]["flow_lph"]:.2f} L/h against {base["expected_lph"]:.2f} L/h expected. The aggregate baseline reports no anomaly.', y)
rows = []
for step in steps:
    reading = step["reading"]
    names = " + ".join(row for i, row in enumerate("ABCD") if reading["mask"] & 1 << i)
    rows.append((names, f'{step["expected_lph"]:.2f}', f'{reading["flow_lph"]:.2f}', f'{step["residual_lph"]:+.2f}'))
y = table(y+10, ("Open branches", "Expected L/h", "Observed L/h", "Normalized Δ L/h"), rows, (11, 167, 269, 378))
y = para("The final pattern separates row A's excess from row C's deficit. The seeded run checks A before repair, rejects the unrepaired reading, then confirms A and C after restoring their hydraulic coefficients.", y+8, size=9.9, leading=14, color=MUTED)
y = heading("Calibration and decision rules", y+17)
y = para("<b>Commission.</b> Fit healthy pressure-normalized flow for each branch and the clean filter's head-loss curve. The solver uses an emitter exponent of 0.5. Normalize measured flow to 10 m of water head before comparing against healthy branches.", y)
y = para("<b>Probe.</b> Maintain a posterior over healthy, one-fault and two-fault hypotheses. Rank safe nonempty valve patterns by information gain. A healthy call needs probes that distinguish every pair of branches. Use direct branch checks when model confidence or fit is insufficient.", y+8)
y = para("<b>Act.</b> Flag excess for leak inspection, deficit for a kink or blocked emitters, and use the two taps to check shared pressure faults. Require two in-band readings after service. Faults with indistinguishable same-branch signatures still require physical inspection.", y+8)
done(2, y)

page("EVIDENCE  /  SIMULATION AND WET BENCH")
label("Measured simulation results", M, 68, 28, "Display", INK)
y = para(f'EPANET solved {summary["trials"]} seeded trials on newly drawn four-row layouts. Each layout was commissioned healthy. Six classes covered healthy flow, single leak, single blockage, filter restriction, low supply and opposing branch faults. Methods received matched noise for the same valve pattern. [{c_epanet}]', 110)
m = summary["methods"]
n = summary["per_case"]
rows = [(name, f'{m[key]["masked_exact"]}/{n}', f'{m[key]["masked_seconds"]:.1f} s', f'{m[key]["masked_liters"]:.3f} L')
        for key, name in (("passive", "Total-flow baseline"), ("sequential", "Scheduled row scan"), ("adaptive", "RowProbe"))]
y = heading("Opposing faults on separate rows", y+15)
y = table(y+3, ("Method", "Exact pairs", "Mean audit time", "Mean test water"), rows, (11, 194, 281, 393))
y = para(f'RowProbe matched the scheduled scan on {n} masked cases, with 26% less modeled time and 19% more modeled water. Each modeled probe takes 25 seconds including settling. Both active methods had zero false flags in {n} healthy trials. The total-flow baseline has no row output and raised no alarm on these masked cases.', y+8)
w = stress["groups"]["weak_pair"]["adaptive"]["exact"]
h = stress["groups"]["noisy_pair"]["adaptive"]["exact"]
y = para(f'<b>Stress cases.</b> Across separate stress sets, RowProbe found {w}/{n} weaker pairs (2.5–4.5 L/h per row) and {h}/{n} regular-size pairs with higher flow noise. These cases set a practical target for instrument repeatability.', y+8)
y = heading("From the simulator to a wet bench", y+16)
y = para("<b>Hardware.</b> Four rows with eight 2 L/h emitters each, low-pressure 12 V valves, regulated pump and relief, two pressure transducers and a 5 kg load cell. An ESP32 drives the valves and cuts pump power on sensor, pressure or serial faults. The USB adapter estimates flow from mass loss and rejects unstable windows.", y)
y = para("<b>Bench validation.</b> Calibrate flow independently with timed catch cups and pressure with a reference gauge. Check STOP, watchdog, pressure trip and physical cutoff. Execute the 24 blinded wet-case screening plan, then extend the masked set. Record task time, test water, false isolation and repair confirmation. Field deployment would use a shared inline meter and site commissioning.", y+8)
box(M, y+13, SPAN, 67, TINT, 6)
label("TECHNOLOGY READINESS", M+13, y+22, 8.7)
para(f"Simulation validation is complete. Physical assembly and integrated wet tests are pending. The entry requires TRL above 3. Claim TRL 4 only after recording successful laboratory validation. [{c_nasa}]", y+39, M+13, SPAN-26, 9.8, 13)
done(3, y+80)
pdf.save()
print(args.output)
