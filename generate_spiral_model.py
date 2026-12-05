#!/usr/bin/env python3
"""
ATC Spiral Development Model — Diagram Generator
Produces a visual spiral with 3 iterations x 4 phases, matching the
curved-arrow circular style from the reference image.
Output: ATC_Spiral_Model_Diagram.html
"""
import math

# ── helpers ──────────────────────────────────────────────────────────────────
def pol(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)

def spiral_strip(cx, cy, r_is, r_ie, a_s, a_e, bw, col, n=120):
    """Filled polygon for one spiral-band segment (outer arc + inner arc reversed)."""
    outer, inner = [], []
    for i in range(n + 1):
        t   = i / n
        ang = math.radians(a_s + (a_e - a_s) * t)
        ri  = r_is + (r_ie - r_is) * t
        ro  = ri + bw
        outer.append((cx + ro * math.cos(ang), cy + ro * math.sin(ang)))
        inner.append((cx + ri * math.cos(ang), cy + ri * math.sin(ang)))
    pts = outer + list(reversed(inner))
    ps  = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (f'<polygon points="{ps}" fill="{col}" '
            f'stroke="white" stroke-width="1.8" stroke-linejoin="round"/>\n')

def div_line(cx, cy, r1, r2, deg, col="#FFFFFF", w=2):
    x1, y1 = pol(cx, cy, r1, deg)
    x2, y2 = pol(cx, cy, r2, deg)
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" '
            f'x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{col}" stroke-width="{w}"/>\n')

def txt(x, y, lines, sz=13, col="#333", wt="bold", anchor="middle"):
    if isinstance(lines, str):
        lines = lines.split("\n")
    lh  = sz * 1.55
    top = y - (len(lines) - 1) * lh / 2
    out = ""
    for i, ln in enumerate(lines):
        yy = top + i * lh
        out += (f'<text x="{x:.1f}" y="{yy:.1f}" '
                f'text-anchor="{anchor}" dominant-baseline="middle" '
                f'font-family="Arial,Helvetica,sans-serif" '
                f'font-size="{sz}" font-weight="{wt}" fill="{col}">'
                f'{ln}</text>\n')
    return out

def arrowhead_up(cx, cy, r_inner, r_outer, angle_deg, col):
    """Arrowhead at the end of the spiral, pointing CW (upward at left side)."""
    rmid  = (r_inner + r_outer) / 2
    extra = (r_outer - r_inner) * 0.55
    tang  = angle_deg - 90        # CW tangent direction from the end angle
    tip   = pol(cx, cy, rmid,           angle_deg + 12)
    bo    = pol(cx, cy, r_outer + extra, angle_deg - 4)
    bi    = pol(cx, cy, r_inner - extra, angle_deg - 4)
    ps    = f"{tip[0]:.1f},{tip[1]:.1f} {bo[0]:.1f},{bo[1]:.1f} {bi[0]:.1f},{bi[1]:.1f}"
    return f'<polygon points="{ps}" fill="{col}"/>\n'

# ── layout constants ──────────────────────────────────────────────────────────
W, H   = 900, 900
CX, CY = 450, 450

R_START = 42          # inner radius of first spiral band
STEP    = 27          # radial growth per 90° segment
BW      = STEP + 2    # band width (slight overlap for seamless joins)
N_ITER  = 3
N_PH    = 4
N_SEG   = N_ITER * N_PH   # 12 total segments

A0 = 180   # starting angle: upper-left quadrant (Planning), going CW

# ── per-iteration colour gradient (lighter → darker) ─────────────────────────
# Phase 0: Planning  | 1: Risk Analysis  | 2: Engineering  | 3: Evaluation
COLS = [
    ["#82CDE0", "#3B9DBE", "#1D6F8A"],   # Planning   : light-teal → dark-teal
    ["#F4A580", "#D95F3B", "#A13520"],   # Risk       : light-red  → dark-red
    ["#7DCF98", "#3FA865", "#206B3F"],   # Engineering: light-green→ dark-green
    ["#C9AADF", "#8B5DB5", "#573882"],   # Evaluation : light-purple→dark-purple
]

# ── ATC content inside each strip ────────────────────────────────────────────
#    Indexed as [phase][iteration]
ATC_CONTENT = {
    (0, 0): "Define Scope\n& Stakeholders",
    (0, 1): "Refine ATC\nRequirements",
    (0, 2): "Finalize\nSystem Design",
    (1, 0): "Identify\nKey Risks",
    (1, 1): "Radar Latency\n& DoS Risks",
    (1, 2): "Security &\nIntegration Risks",
    (2, 0): "Feasibility\nReport",
    (2, 1): "ATC Prototype\n+ Module Tests",
    (2, 2): "Production\nBuild & Certify",
    (3, 0): "Stakeholder\nReview",
    (3, 1): "Controller\nUsability Test",
    (3, 2): "CAA / FAA\nSign-off",
}

# ── quadrant label definitions ────────────────────────────────────────────────
QUAD = {
    0: ("🗂️ PLANNING",          225, "#1D6F8A"),   # upper-left
    1: ("⚠️ RISK ANALYSIS",     315, "#A13520"),   # upper-right
    2: ("⚙️ ENGINEERING",        45, "#206B3F"),   # lower-right
    3: ("✅ CUSTOMER\nEVALUATION", 135, "#573882"), # lower-left
}

QUAD_DETAIL = {
    0: "Objectives\nAlternatives\nConstraints",
    1: "Identify Risks\nBuild Prototypes\nResolve Issues",
    2: "Develop &\nVerify Solution\nRun Tests",
    3: "Review Progress\nCollect Feedback\nApprove Next Phase",
}

# ── build SVG ─────────────────────────────────────────────────────────────────
svg = (
    f'<svg width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg">\n'
    f'  <defs>\n'
    f'    <filter id="shadow">\n'
    f'      <feDropShadow dx="0" dy="2" stdDeviation="6" flood-color="#00000025"/>\n'
    f'    </filter>\n'
    f'    <radialGradient id="bggrad" cx="50%" cy="50%" r="50%">\n'
    f'      <stop offset="0%" stop-color="#F0F4F8"/>\n'
    f'      <stop offset="100%" stop-color="#DCE4EE"/>\n'
    f'    </radialGradient>\n'
    f'  </defs>\n'
    f'  <rect width="{W}" height="{H}" fill="url(#bggrad)"/>\n'
)

# Subtle quadrant background shading
R_OUTER_MAX  = R_START + N_SEG * STEP + BW
R_SHADE      = R_OUTER_MAX + 90
QUAD_SHADE   = ["#E8F4F8", "#FEF0EB", "#EBF7F0", "#F4EEF9"]
for phase in range(4):
    a_s = A0 + phase * 90
    a_e = a_s + 90
    pts = [(CX, CY)]
    for i in range(61):
        t = i / 60
        a = math.radians(a_s + (a_e - a_s) * t)
        pts.append((CX + R_SHADE * math.cos(a), CY + R_SHADE * math.sin(a)))
    ps = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    svg += f'  <polygon points="{ps}" fill="{QUAD_SHADE[phase]}" opacity="0.55"/>\n'

# Quadrant dividing lines (background, extend into corners)
for angle in [180, 270, 0, 90]:
    svg += div_line(CX, CY, 0, R_SHADE, angle, "#CBDCE8", 1)

# ── Draw 12 spiral segments ──────────────────────────────────────────────────
for i in range(N_SEG):
    ph  = i % N_PH
    itr = i // N_PH
    a_s = A0 + i * 90
    a_e = a_s + 90
    r_is = R_START + i * STEP
    r_ie = R_START + (i + 1) * STEP
    col  = COLS[ph][itr]
    svg += spiral_strip(CX, CY, r_is, r_ie, a_s, a_e, BW, col)

# White dividing lines at each quadrant boundary (over the spiral)
svg += div_line(CX, CY, R_START, R_OUTER_MAX, 180, "#FFFFFF", 2.5)
svg += div_line(CX, CY, R_START, R_OUTER_MAX, 270, "#FFFFFF", 2.5)
svg += div_line(CX, CY, R_START, R_OUTER_MAX, 0,   "#FFFFFF", 2.5)
svg += div_line(CX, CY, R_START, R_OUTER_MAX, 90,  "#FFFFFF", 2.5)

# Iteration boundary dashed circles
for it in range(N_ITER):
    r_bnd = R_START + (it + 1) * N_PH * STEP
    svg += (f'  <circle cx="{CX}" cy="{CY}" r="{r_bnd:.1f}" '
            f'fill="none" stroke="white" stroke-width="2" '
            f'stroke-dasharray="7,5" opacity="0.8"/>\n')
    # Iteration label at top of each boundary circle
    ix, iy = pol(CX, CY, r_bnd - STEP * 1.5, 270)  # above top of that ring
    label_text = f"Iteration {it+1}"
    svg += txt(ix, iy, label_text, 10, "#FFFFFF", "bold")

# Arrowhead at the end of the spiral (last segment end → angle A0 + 12*90 = 1260° ≡ 180°)
last_r_is = R_START + (N_SEG - 1) * STEP
last_r_oe = last_r_is + BW
last_col  = COLS[(N_SEG - 1) % N_PH][(N_SEG - 1) // N_PH]
svg += arrowhead_up(CX, CY, last_r_is, last_r_oe, A0 + N_SEG * 90, last_col)

# ATC content text inside each segment
for i in range(N_SEG):
    ph    = i % N_PH
    itr   = i // N_PH
    a_mid = (A0 + i * 90) + 45         # midpoint angle of this segment
    r_is  = R_START + i * STEP
    r_mid = r_is + BW / 2 + STEP / 2   # radial centre of band
    lx, ly = pol(CX, CY, r_mid, a_mid)
    content = ATC_CONTENT.get((ph, itr), "")
    font_sz = 8.0 if itr == 0 else (9.0 if itr == 1 else 9.5)
    svg += txt(lx, ly, content, font_sz, "#FFFFFF", "bold")

# ── Dark center disc ─────────────────────────────────────────────────────────
svg += f'  <circle cx="{CX}" cy="{CY}" r="42" fill="#1A202C" filter="url(#shadow)"/>\n'
svg += txt(CX, CY - 8,  "SPIRAL", 11, "#FFFFFF", "bold")
svg += txt(CX, CY + 8,  "MODEL",  10, "#94A3B8", "600")

# ── Quadrant corner labels ────────────────────────────────────────────────────
R_HEAD = R_OUTER_MAX + 56
R_DET  = R_OUTER_MAX + 85

for phase in range(4):
    heading, angle, col = QUAD[phase]
    hx, hy = pol(CX, CY, R_HEAD, angle)
    svg += txt(hx, hy, heading, 15, col, "bold")

    # Detail text slightly further out
    dx, dy = pol(CX, CY, R_DET + 25, angle)
    detail = QUAD_DETAIL[phase]
    svg += txt(dx, dy, detail, 10, "#4A5568", "600")

# ── START label ───────────────────────────────────────────────────────────────
sx, sy = pol(CX, CY, R_START - 18, A0 + 20)
svg += txt(sx, sy, "START", 9, "#1D6F8A", "bold")

# ── Legend box bottom-centre ─────────────────────────────────────────────────
leg_items = [
    ("#3B9DBE", "Planning — Objectives, Alternatives, Constraints"),
    ("#D95F3B", "Risk Analysis — Identify & Resolve Risks"),
    ("#3FA865", "Engineering — Develop, Verify & Test"),
    ("#8B5DB5", "Customer Evaluation — Review, Feedback, Approve"),
]
leg_y0 = H - 82
svg += (f'  <rect x="140" y="{leg_y0 - 10}" width="620" height="74" rx="10" '
        f'fill="white" opacity="0.82" stroke="#CBD5E0" stroke-width="1"/>\n')
for k, (lc, lt) in enumerate(leg_items):
    col_x = 152 + (k % 2) * 305
    row_y = leg_y0 + 8 + (k // 2) * 26
    svg += (f'  <rect x="{col_x}" y="{row_y - 7}" width="14" height="14" '
            f'rx="3" fill="{lc}"/>\n')
    svg += txt(col_x + 20, row_y + 0.5, lt, 10, "#2D3748", "600", "start")

svg += '</svg>\n'

# ── HTML shell ────────────────────────────────────────────────────────────────
html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>ATC Spiral Model</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: linear-gradient(135deg, #E8EEF4 0%, #D0DCE8 100%);
      font-family: Arial, Helvetica, sans-serif;
      padding: 24px;
    }}
    .card {{
      background: #fff;
      border-radius: 20px;
      box-shadow: 0 10px 48px rgba(0,0,0,.14);
      padding: 30px 32px 24px;
      text-align: center;
      max-width: 960px;
      width: 100%;
    }}
    h1 {{
      font-size: 22px;
      color: #1A202C;
      font-weight: 700;
      margin-bottom: 6px;
    }}
    .sub {{
      font-size: 13px;
      color: #718096;
      margin-bottom: 22px;
    }}
    svg {{ max-width: 100%; height: auto; display: block; margin: 0 auto; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>Spiral Development Model</h1>
    <p class="sub">
      Real-Time Air Traffic Control (ATC) System &nbsp;|&nbsp;
      3 Iterations &nbsp;&middot;&nbsp; 4 Phases per Iteration &nbsp;&middot;&nbsp;
      Each Loop Delivers Greater System Maturity
    </p>
    {svg}
  </div>
</body>
</html>"""

out = r"C:\Users\DHIVYA\Desktop\hebap_fds\ATC_Spiral_Model_Diagram.html"
with open(out, "w", encoding="utf-8") as fh:
    fh.write(html)
print("Saved:", out)
