"""
ATC Spiral Model — generates ATC_Spiral_Model.png
Run:  python generate_iterative_model.py
"""
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import Wedge
from matplotlib.lines import Line2D

# ── Canvas ─────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(16, 16))
ax.set_aspect('equal')
ax.set_xlim(-10, 10)
ax.set_ylim(-10, 10)
ax.axis('off')
fig.patch.set_facecolor('#FFFFFF')

# ── Quadrant config  (theta1, theta2, bg, border, text_color, header) ─────
QUADS = [
    (0,   90,  '#D6EAF8', '#1A5276', '#1A5276', 'Q1 — PLANNING\nObjectives · Constraints · Alternatives'),
    (90,  180, '#FDEDEC', '#922B21', '#922B21', 'Q2 — RISK ANALYSIS\nIdentify · Prototype · Resolve'),
    (180, 270, '#E9F7EF', '#1E8449', '#1E8449', 'Q3 — ENGINEERING\nDevelop · Code · Test · Verify'),
    (270, 360, '#FEF9E7', '#9A7D0A', '#7D6608', 'Q4 — EVALUATION\nReview · Feedback · Approve'),
]

MAX_R    = 8.8
RADII    = [0.0, 2.2, 4.4, 6.6, 8.8]   # ring boundaries (0 = centre)
MID_R    = [(RADII[i] + RADII[i+1]) / 2 for i in range(4)]  # mid-radius per iter

# ── Draw background quadrant wedges ────────────────────────────────────────
for t1, t2, bg, border, tc, _ in QUADS:
    w = Wedge((0, 0), MAX_R, t1, t2,
              facecolor=bg, edgecolor=border,
              linewidth=2.2, alpha=0.28, zorder=0)
    ax.add_patch(w)

# ── Concentric dashed rings ────────────────────────────────────────────────
for r in RADII[1:]:
    ax.add_patch(plt.Circle((0, 0), r, fill=False,
                             color='#AAAAAA', lw=0.9, ls='--', zorder=1))

# ── Dividing axes lines ────────────────────────────────────────────────────
for angle in [0, 90, 180, 270]:
    rad = np.radians(angle)
    ax.plot([0, MAX_R * np.cos(rad)], [0, MAX_R * np.sin(rad)],
            color='#666666', lw=1.1, ls='-', zorder=2)

# ── Spiral path (4 full turns, centre → outer) ─────────────────────────────
theta = np.linspace(0, 4 * 2 * np.pi, 3000)
r_spi = np.linspace(0.05, RADII[-1] * 0.98, 3000)
ax.plot(r_spi * np.cos(theta), r_spi * np.sin(theta),
        color='#2C3E50', lw=2.6, zorder=5, solid_capstyle='round')

# ── Iteration box data ─────────────────────────────────────────────────────
# Each tuple: (iter_index 0-3, quad_index 0-3, short_title, bullet_lines)
BOXES = [
    # ── ITERATION 1 ─────────────────────────────────────────────────────────
    (0, 0, '📋 Define Scope',
     ['• ATC system boundaries', '• Stakeholder mapping', '• Budget & timeline']),
    (0, 1, '⚠ Risk: Scope Creep',
     ['⚠ Stakeholder misalign', '⚠ Unclear requirements', '✦ Prototype: UI mockup']),
    (0, 2, '📄 Feasibility Report',
     ['📄 System charter', '📄 Use-case catalog', '📄 Scope agreement']),
    (0, 3, '✅ Go / No-Go Gate',
     ['👥 Stakeholder review', '✓ Scope approved', '→ Plan Iteration 2']),

    # ── ITERATION 2 ─────────────────────────────────────────────────────────
    (1, 0, '📝 Requirements Spec',
     ['• Radar latency < 2 s', '• ICAO compliance', '• Controller workflows']),
    (1, 1, '⚠ Risk: Latency Spike',
     ['⚠ Feed latency > 2 s', '⚠ Format mismatch', '✦ Prototype: Feed parser']),
    (1, 2, '📄 SRS & Wireframes',
     ['📄 SRS v1.0', '📄 Data-flow diagrams', '📄 HMI wireframes']),
    (1, 3, '✅ Requirements OK',
     ['👥 Usability testing', '✓ SRS signed off', '→ Plan Iteration 3']),

    # ── ITERATION 3 ─────────────────────────────────────────────────────────
    (2, 0, '🏗 System Design',
     ['• API contracts', '• DB schema', '• Module interfaces']),
    (2, 1, '⚠ Risk: Threading',
     ['⚠ Thread-safety bugs', '⚠ Scheduler overload', '✦ Prototype: Flight tracker']),
    (2, 2, '💻 Working Prototype',
     ['💻 Radar integration', '💻 Conflict detection', '💻 HMI prototype']),
    (2, 3, '✅ Simulation Review',
     ['👥 ATC simulation run', '✓ Performance benchmarks', '→ Plan Iteration 4']),

    # ── ITERATION 4 ─────────────────────────────────────────────────────────
    (3, 0, '🔧 Detailed Design',
     ['• Performance thresholds', '• Failover & DR strategy', '• Security model']),
    (3, 1, '⚠ Risk: Security',
     ['⚠ DoS vulnerabilities', '⚠ Peak traffic surge', '✦ Prototype: Pen-test bench']),
    (3, 2, '🚀 Full Production',
     ['🚀 All modules integrated', '🚀 500-aircraft load test', '🚀 All tests passed']),
    (3, 3, '✅ FAA / CAA Sign-off',
     ['👥 User acceptance test', '✓ Regulatory audit', '✓ Handover to Ops']),
]

QUAD_STYLE = [
    ('#D6EAF8', '#1A5276'),   # Q1 Planning
    ('#FDEDEC', '#922B21'),   # Q2 Risk
    ('#E9F7EF', '#1E8449'),   # Q3 Engineering
    ('#FEF9E7', '#9A7D0A'),   # Q4 Evaluation
]

for iter_i, quad_i, title, bullets in BOXES:
    t1, t2 = QUADS[quad_i][0], QUADS[quad_i][1]
    mid_ang = np.radians((t1 + t2) / 2)
    r = MID_R[iter_i]
    x = r * np.cos(mid_ang)
    y = r * np.sin(mid_ang)
    bg, border = QUAD_STYLE[quad_i]
    content = f"$\\bf{{{title}}}$\n" + "\n".join(bullets)
    ax.annotate(
        content, xy=(x, y),
        ha='center', va='center', fontsize=7.4,
        color='#1C1C1C', zorder=8, linespacing=1.45,
        bbox=dict(boxstyle='round,pad=0.38', facecolor=bg,
                  edgecolor=border, linewidth=1.6, alpha=0.97)
    )

# ── Iteration ring labels ──────────────────────────────────────────────────
ITER_LABELS = ['Iteration 1\nConcept', 'Iteration 2\nRequirements',
               'Iteration 3\nDesign & Proto', 'Iteration 4\nProduction']
for i, label in enumerate(ITER_LABELS):
    r = RADII[i + 1]
    ax.text(-r * 0.707 - 0.1, r * 0.707 + 0.1, label,
            ha='right', va='bottom', fontsize=7.8,
            fontweight='bold', color='#34495E',
            bbox=dict(boxstyle='round,pad=0.2', facecolor='#EAECEE',
                      edgecolor='#BDC3C7', linewidth=1.0, alpha=0.9))

# ── Quadrant header labels (outer corners) ─────────────────────────────────
CORNER_POS = [(6.8, 7.5), (-6.8, 7.5), (-6.8, -7.5), (6.8, -7.5)]
for i, (cx, cy) in enumerate(CORNER_POS):
    t1, t2, bg, border, tc, header = QUADS[i]
    ax.text(cx, cy, header,
            ha='center', va='center', fontsize=8.5,
            fontweight='bold', color=tc, zorder=11,
            bbox=dict(boxstyle='round,pad=0.4', facecolor=bg,
                      edgecolor=border, linewidth=2.0, alpha=0.95))

# ── Centre "START" marker ──────────────────────────────────────────────────
ax.text(0, 0, '🔄\nSTART', ha='center', va='center', fontsize=10,
        fontweight='bold', color='#2C3E50', zorder=12,
        bbox=dict(boxstyle='circle,pad=0.4', facecolor='white',
                  edgecolor='#2C3E50', linewidth=2.2))

# ── Deployment box ────────────────────────────────────────────────────────
ax.text(0, -9.5,
        '🏁  DEPLOYMENT  ·  System Live — ATC Operations Active\n'
        'Stack: ASTERIX Cat-48  ·  Apache Kafka  ·  PostgreSQL  ·  React + WebSocket',
        ha='center', va='center', fontsize=9.5, fontweight='bold',
        color='white', zorder=12,
        bbox=dict(boxstyle='round,pad=0.5', facecolor='#1E8449',
                  edgecolor='#145A32', linewidth=2.2))

# Arrow from V4 area toward deploy
ax.annotate('', xy=(0, -8.95), xytext=(0.8, -8.3),
            arrowprops=dict(arrowstyle='->', color='#1E8449', lw=2.2))

# ── Title ─────────────────────────────────────────────────────────────────
ax.text(0, 9.5,
        'Real-Time Air Traffic Control System\nSpiral Development Model — 4 Iterations',
        ha='center', va='center', fontsize=13, fontweight='bold',
        color='#1A1A2E', zorder=12,
        bbox=dict(boxstyle='round,pad=0.5', facecolor='#EBF5FB',
                  edgecolor='#1A5276', linewidth=2.2))

# ── Legend ────────────────────────────────────────────────────────────────
legend_handles = [
    mpatches.Patch(facecolor='#D6EAF8', edgecolor='#1A5276', label='Q1 — Planning'),
    mpatches.Patch(facecolor='#FDEDEC', edgecolor='#922B21', label='Q2 — Risk Analysis'),
    mpatches.Patch(facecolor='#E9F7EF', edgecolor='#1E8449', label='Q3 — Engineering'),
    mpatches.Patch(facecolor='#FEF9E7', edgecolor='#9A7D0A', label='Q4 — Evaluation'),
    Line2D([0], [0], color='#2C3E50', lw=2.5,  label='Spiral Path (iter 1→4)'),
]
ax.legend(handles=legend_handles, loc='lower left', fontsize=9,
          framealpha=0.95, edgecolor='#CCCCCC',
          bbox_to_anchor=(-0.01, -0.01))

plt.tight_layout()
plt.savefig('ATC_Spiral_Model.png', dpi=180, bbox_inches='tight',
            facecolor='white')
plt.show()
print("✅  Saved → ATC_Spiral_Model.png")
