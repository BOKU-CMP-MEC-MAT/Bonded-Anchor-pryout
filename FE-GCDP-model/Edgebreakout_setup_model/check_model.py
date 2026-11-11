"""Static consistency check of the Edgebreakout set-up (no solver needed).

1. bounding box of every element set against the expected geometry (c as in mesh/generate_edgebreakout_setup.py)
2. every set / surface referenced by Edgebreakout.inp exists in the meshes
3. no C3D8R left in the patched meshes
4. scaled Jacobian of every hex (corner nodes): concrete >= SJ_MIN_CONCRETE, steel >= SJ_MIN_STEEL
Run from this folder:  python3 check_model.py
"""
import re
import sys

import numpy as np

c = 150.0                  # must equal c in mesh/generate_edgebreakout_setup.py
ZI = 3 * c                 # inner face of the support plate (z = -ZI), plate 50 wide, timber 200 centred under it
SJ_MIN_CONCRETE = 0.2
SJ_MIN_STEEL = 0.5
_NB = ((1, 3, 4), (2, 0, 5), (3, 1, 6), (0, 2, 7), (7, 5, 0), (4, 6, 1), (5, 7, 2), (6, 4, 3))
EXPECT = {
    "steel": {
        "anchor": ((-8, -100, -8), (8, 46, 0)),
        "mortar": ((-9, -100, -9), (9, 0, 0)),
        "sleeve": ((-25, 0, -25), (25, 20, 0)),
        "washer": ((-28, 20, -28), (28, 26, 0)),
        "nut": ((-13.86, 26, -12), (13.86, 40, 0)),
        "csection": ((-55, 0, -50), (55, 80, 0)),
        "lbeam": ((-350, 0, -150), (c + 100, 100, -50)),
        "plate": ((c - 50, 0, -(ZI + 50)), (c, 10, -ZI)),
        "hplate": ((c, -50, -(ZI + 50)), (c + 10, 0, -ZI)),
        "timber": ((-350, -400, -(ZI + 125)), (c, -300, -(ZI - 75))),
    },
    "concrete": {"dummy": ((-350, -300, -(3 * c + 170)), (c, 0, 0)), "concrete": ((-350, -300, -(3 * c + 170)), (c, 0, 0))},
}


def scaled_jacobian(P):
    sj = np.full(P.shape[0], np.inf)
    for k, (a, b, d) in enumerate(_NB):
        e1, e2, e3 = P[:, a] - P[:, k], P[:, b] - P[:, k], P[:, d] - P[:, k]
        det = np.einsum("ij,ij->i", e1, np.cross(e2, e3))
        sj = np.minimum(sj, det / (np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1) * np.linalg.norm(e3, axis=1)))
    return sj


def read(fn):
    nodes, elems, nsets, surfs, cur, mode = {}, {}, {}, set(), None, None
    for line in open(fn):
        if line.startswith("**"):
            continue
        if line.startswith("*"):
            u = line.upper()
            mode = None
            if u.startswith("*NODE"):
                mode = "node"
            elif u.startswith("*ELEMENT"):
                mode = "elem"
                cur = re.search(r"ELSET=(\w+)", line, re.I).group(1).lower()
                elems.setdefault(cur, [])
            elif u.startswith("*NSET"):
                mode = "nset"
                cur = re.search(r"NSET=(\w+)", line, re.I).group(1).lower()
                nsets.setdefault(cur, [])
            elif u.startswith("*SURFACE"):
                surfs.add(re.search(r"NAME=(\w+)", line, re.I).group(1).lower())
            continue
        t = [x for x in line.replace("\n", "").split(",") if x.strip()]
        if mode == "node":
            nodes[int(t[0])] = (float(t[1]), float(t[2]), float(t[3]))
        elif mode == "elem":
            elems[cur].append([int(x) for x in t[1:]]) if len(t) > 1 else None
        elif mode == "nset":
            nsets[cur].extend(int(x) for x in t)
    return nodes, elems, nsets, surfs


ok = True
allsets, allsurfs = set(), set()
for part, fn in (("steel", "mesh/modified/steel.inp"), ("concrete", "mesh/modified/concrete.inp")):
    nodes, elems, nsets, surfs = read(fn)
    allsets |= set(nsets)
    allsurfs |= surfs
    txt = open(fn).read().upper()
    if "TYPE=C3D8R" in txt:
        print(f"FAIL {fn}: C3D8R present")
        ok = False
    for name, (lo, hi) in EXPECT[part].items():
        ids = set(n for e in elems.get(name, []) for n in e)
        if not ids:
            print(f"FAIL {part}.{name}: empty element set")
            ok = False
            continue
        pts = [nodes[i] for i in ids]
        mn = tuple(min(p[k] for p in pts) for k in range(3))
        mx = tuple(max(p[k] for p in pts) for k in range(3))
        good = all(abs(mn[k] - lo[k]) < 0.5 and abs(mx[k] - hi[k]) < 0.5 for k in range(3))
        ok &= good
        print(f"{'ok  ' if good else 'FAIL'} {part}.{name:9s} n_el={len(elems[name]):6d} min={tuple(round(v, 2) for v in mn)} max={tuple(round(v, 2) for v in mx)}")
    # the concrete is stored twice (dummy + concrete copy): count the 'dummy' elements only
    cells = [e[:8] for name, el in elems.items() if not (part == "concrete" and name == "concrete") for e in el]
    sj = scaled_jacobian(np.array([[nodes[i] for i in e] for e in cells]))
    lim = SJ_MIN_CONCRETE if part == "concrete" else SJ_MIN_STEEL
    good = sj.min() >= lim
    ok &= good
    print(f"{'ok  ' if good else 'FAIL'} {part} scaled Jacobian: min {sj.min():.3f} (limit {lim}), {int((sj < 0.3).sum())} hexes below 0.3 of {len(sj)}")
    for k, v in nsets.items():
        print(f"     nset {part}.{k}: {len(set(v))} nodes")

deck = open("Edgebreakout.inp").read()
refs = set(m.lower() for m in re.findall(r"(?:steel|concrete)-1\.(\w+)", deck))
elsets_ok = set(["anchor", "mortar", "sleeve", "washer", "nut", "csection", "lbeam", "plate", "hplate", "timber", "concrete", "dummy"])
for r in sorted(refs):
    if r not in allsets and r not in allsurfs and r not in elsets_ok:
        print(f"FAIL deck references steel-1/concrete-1.{r}: not in the meshes")
        ok = False
print("ALL CHECKS PASSED" if ok else "CHECKS FAILED")
sys.exit(0 if ok else 1)
