import math

width, height = 1100, 1100
cx, cy = width / 2, height / 2

svg = f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" style="background-color:white; font-family:Arial, sans-serif;">
  <defs>
    <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#0055aa" />
    </marker>
  </defs>

  <!-- Axes -->
  <line x1="100" y1="{cy}" x2="{width-100}" y2="{cy}" stroke="#ccc" stroke-width="2" stroke-dasharray="10,10" />
  <line x1="{cx}" y1="100" x2="{cx}" y2="{height-100}" stroke="#ccc" stroke-width="2" stroke-dasharray="10,10" />

  <!-- Quadrant Backgrounds -->
  <rect x="100" y="100" width="{cx-100}" height="{cy-100}" fill="#f0fafe" opacity="0.4"/>
  <rect x="{cx}" y="100" width="{cx-100}" height="{cy-100}" fill="#fef0f0" opacity="0.4"/>
  <rect x="{cx}" y="{cy}" width="{cx-100}" height="{cy-100}" fill="#f0fef0" opacity="0.4"/>
  <rect x="100" y="{cy}" width="{cx-100}" height="{cy-100}" fill="#fcf0fe" opacity="0.4"/>

  <!-- Titles -->
  <text x="{cx - 240}" y="140" font-size="24" font-weight="bold" fill="#333" text-anchor="middle">1. Determine Objectives,</text>
  <text x="{cx - 240}" y="175" font-size="22" fill="#555" text-anchor="middle">Alternatives, Constraints</text>

  <text x="{cx + 240}" y="140" font-size="24" font-weight="bold" fill="#333" text-anchor="middle">2. Evaluate Alternatives,</text>
  <text x="{cx + 240}" y="175" font-size="22" fill="#555" text-anchor="middle">Identify &amp; Resolve Risks</text>

  <text x="{cx + 240}" y="{height - 175}" font-size="24" font-weight="bold" fill="#333" text-anchor="middle">3. Develop &amp; Verify</text>
  <text x="{cx + 240}" y="{height - 140}" font-size="22" fill=\"#555\" text-anchor="middle">Next-Level Product</text>

  <text x="{cx - 240}" y="{height - 160}" font-size="24" font-weight="bold" fill="#333" text-anchor="middle">4. Plan Next Phases</text>
'''

path_points = []
start_theta = 3 * math.pi / 4
num_points = 2000
revolutions = 3.5

for i in range(num_points):
    t_travel = i * (revolutions * 2 * math.pi) / num_points
    theta = start_theta - t_travel
    r = 20 + 38 * (t_travel / math.pi)
    x = cx + r * math.cos(theta)
    y = cy - r * math.sin(theta)
    path_points.append(f"{x:.2f} {y:.2f}")

svg += f'  <polyline points="{" ".join(path_points)}" fill="none" stroke="#0055aa" stroke-width="5" marker-end="url(#arrowhead)" />\n'

annotations = [
    (1.2, "Core Radar Sys."),
    (2.2, "Flight Plans"),
    (3.2, "Collision Avoid.")
]

for rev_count, desc in annotations:
    t_travel = (rev_count * 2 * math.pi)
    theta = start_theta - t_travel + math.pi/4
    r = 20 + 38 * (t_travel / math.pi)
    x = cx + r * math.cos(theta)
    y = cy - r * math.sin(theta)
    svg += f'  <circle cx="{x}" cy="{y}" r="8" fill="#cc0000" />\n'
    svg += f'  <text x="{x+15}" y="{y-10}" font-size="20" font-weight="bold" fill="#cc0000">Iteration {int(rev_count)}: {desc}</text>\n'

svg += '</svg>'

with open("ATC_Spiral_Model.svg", "w", encoding='utf-8') as f:
    f.write(svg)
print("Perfect spiral SVG created successfully!")
