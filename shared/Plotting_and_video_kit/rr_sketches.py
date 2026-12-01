"""Specimen sketches of the calibration figure (top row of figures/calibration_tests.pdf).
Copied verbatim from Paper_anchor_overleaf/scripts/generate_paper_figures.py (plot_calibration), so that the
coordinator's comparison figure and the paper figure are identical. Dimensions in mm, 9 pt LaTeX labels."""
import numpy as np


def draw_specimens(axes):
    """axes = the three top-row axes (cube, cylinder, notched beam); returns [(ax, title), ...]."""
    panel_titles = []
    from matplotlib.patches import Polygon, Rectangle, Ellipse, FancyArrowPatch, Circle
    INK = '#22262d'
    CONC = dict(front='#d3d7dd', top='#eceef1', side='#b7bcc5')
    STEEL = dict(front='#8d97a7', top='#b9c1cd', side='#6f7a8b')
    DX, DY = 0.42, 0.24                                   # oblique depth direction per mm of depth

    def box(ax, x, y, w, h, d, c, z=2):
        dx, dy = DX * d, DY * d
        ax.add_patch(Polygon([(x, y + h), (x + w, y + h), (x + w + dx, y + h + dy), (x + dx, y + h + dy)], fc=c['top'], ec=INK, lw=0.6, zorder=z))
        ax.add_patch(Polygon([(x + w, y), (x + w + dx, y + dy), (x + w + dx, y + h + dy), (x + w, y + h)], fc=c['side'], ec=INK, lw=0.6, zorder=z))
        ax.add_patch(Rectangle((x, y), w, h, fc=c['front'], ec=INK, lw=0.6, zorder=z + 0.1))

    def dim(ax, p, q, text, off=(0, 0), ha='center', va='center', rot=0):
        ax.add_patch(FancyArrowPatch(p, q, arrowstyle='<|-|>', mutation_scale=5, lw=0.5, color=INK, shrinkA=0, shrinkB=0))
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha=ha, va=va, rotation=rot, fontsize=9,
                bbox=dict(fc='white', ec='none', pad=0.6), zorder=6)

    def load(ax, x, ytop, ybot):
        ax.add_patch(FancyArrowPatch((x, ytop), (x, ybot), arrowstyle='-|>', mutation_scale=7, lw=0.9, color=INK, zorder=6))
        ax.text(x + 14, (ytop + ybot) / 2, r"$F$", fontsize=9, va='center')

    axc, ayl, atp = axes
    # (a) cube 150 mm between two platens
    box(axc, 0, 0, 150, 12, 150, STEEL); box(axc, 0, 12, 150, 150, 150, CONC); box(axc, 0, 162, 150, 12, 150, STEEL)
    load(axc, 105, 262, 215)
    dim(axc, (0, -22), (150, -22), r"150", off=(0, -22))
    dim(axc, (150 + 63 + 20, 12 + 0), (150 + 63 + 20, 162 + 0), r"150", off=(30, 0), rot=0)
    dim(axc, (0 - 6, 174 + 4), (63 - 6, 174 + 36 + 4), r"150", off=(-30, 14))
    axc.set_xlim(-90, 390); axc.set_ylim(-70, 290)
    # (b) cylinder 150 x 300 mm between two platens
    def cyl(ax, cx, y0, h, r, c, rr=0.3, z=2):
        ax.add_patch(Rectangle((cx - r, y0), 2 * r, h, fc=c['front'], ec='none', zorder=z))
        ax.add_patch(Ellipse((cx, y0), 2 * r, 2 * r * rr, fc=c['front'], ec=INK, lw=0.6, zorder=z))
        ax.add_patch(Rectangle((cx - r, y0), 2 * r, h, fc=c['front'], ec='none', zorder=z))
        ax.plot([cx - r, cx - r], [y0, y0 + h], color=INK, lw=0.6, zorder=z + 0.1); ax.plot([cx + r, cx + r], [y0, y0 + h], color=INK, lw=0.6, zorder=z + 0.1)
        ax.add_patch(Ellipse((cx, y0 + h), 2 * r, 2 * r * rr, fc=c['top'], ec=INK, lw=0.6, zorder=z + 0.2))
    cyl(ayl, 120, 0, 12, 82, STEEL); cyl(ayl, 120, 12, 300, 75, CONC); cyl(ayl, 120, 312, 12, 82, STEEL)
    load(ayl, 120, 410, 355)
    dim(ayl, (45, -30), (195, -30), "", off=(0, 0)); ayl.text(120, -62, r"$\varnothing 150$", fontsize=9, ha="center", va="center")
    dim(ayl, (215, 12), (215, 312), r"300", off=(30, 0))
    ayl.set_xlim(-120, 360); ayl.set_ylim(-90, 440)
    # (c) notched beam 400 x 100 x 100 mm, S = 300 mm, a0 = 30 mm
    def roller(ax, xc, yc, r=10.0, depth=110, z=2):
        """Steel cylinder with its axis along the beam depth (oblique direction), as in the numerical model."""
        dx, dy = DX * depth, DY * depth
        n = np.array([-DY, DX]) / np.hypot(DX, DY)
        c0 = np.array([xc, yc]); c1 = c0 + np.array([dx, dy])
        ax.add_patch(Polygon([c0 + r * n, c1 + r * n, c1 - r * n, c0 - r * n], fc=STEEL['side'], ec=INK, lw=0.6, zorder=z))
        ax.add_patch(Circle(tuple(c1), r, fc=STEEL['top'], ec=INK, lw=0.6, zorder=z))
        ax.add_patch(Circle(tuple(c0), r, fc=STEEL['front'], ec=INK, lw=0.6, zorder=z + 0.1))

    for xs in (50, 350):                                  # supports: cylinders under the beam
        roller(atp, xs, -10.0, z=1.5)
    box(atp, 0, 0, 400, 100, 100, CONC, z=2)
    atp.add_patch(Rectangle((197.5, 0), 5, 30, fc=INK, ec=INK, zorder=3))
    roller(atp, 200, 110.0, z=4)                           # load introduced through a cylinder
    load(atp, 200, 205, 128)
    dim(atp, (50, -45), (350, -45), r"$S = 300$", off=(0, 0))
    dim(atp, (0, -100), (400, -100), r"$L = 400$", off=(0, 0))
    dim(atp, (-25, 0), (-25, 100), r"$d = 100$", off=(0, 0), rot=90)
    atp.text(212, 8, r"$a_0 = 30$", fontsize=9, va='bottom', ha='left', zorder=6)
    dim(atp, (400 + 10, 4), (400 + 10 + 42, 28), r"$b = 100$", off=(52, -4), ha='left')
    atp.set_xlim(-105, 540); atp.set_ylim(-150, 250)
    for ax, title in zip((axc, ayl, atp), ["(a) Cube", "(b) Cylinder", "(c) Notched beam"]):
        ax.set_aspect('equal', adjustable='datalim')
        ax.axis('off')
        ax.set_anchor('C')
        panel_titles.append((ax, title))
    return panel_titles
