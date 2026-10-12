"""Element-type patch of the Cubit export (run inside mesh/, after generate_edgebreakout_setup.py).

concrete.inp -> modified/concrete.inp : the interior nodes of badly shaped hexes are moved (smoothConcrete, see
                                         there); 'dummy' stays C3D20R (section with the dummy material); a copy of
                                         its elements (numbers + 900000) is written as elset 'concrete' of type
                                         U004 (GCDP UEL, uelprops_GCDP.inc)
steel.inp    -> modified/steel.inp    : steel parts and timber C3D8R -> C3D8I (no hourglassing under the concentrated
                                         bearing loads), mortar C3D8R -> COH3D8

Fails loudly if a type was not changed (the Cubit export is C3D8R / C3D20R everywhere).
"""
import os
import re
import sys

import numpy as np

OFFSET = 900000
SJ_TARGET = 0.3        # elements below this scaled Jacobian are smoothed
SJ_REPORT = 0.2
STEEL_C3D8I = ("anchor", "sleeve", "washer", "nut", "csection", "lbeam", "plate", "hplate", "timber")
STEEL_COH = ("mortar",)


def element_header(line):
    """(type, elset) of an '*ELEMENT' keyword line, otherwise None"""
    if not line.upper().startswith("*ELEMENT") or line.upper().startswith("*ELEMENT OUTPUT"):
        return None
    t = re.search(r"TYPE\s*=\s*(\w+)", line, re.I)
    s = re.search(r"ELSET\s*=\s*(\w+)", line, re.I)
    return (t.group(1), s.group(1)) if t and s else None


def retype(lines, elset, new_type):
    n = 0
    for i, line in enumerate(lines):
        h = element_header(line)
        if h and h[1].lower() == elset.lower():
            lines[i] = re.sub(r"TYPE\s*=\s*\w+", f"TYPE={new_type}", line, flags=re.I)
            n += 1
    if n != 1:
        raise SystemExit(f"modifyMesh: expected exactly one '*ELEMENT ... ELSET={elset}' block, found {n}")


def copy_elset(lines, elset, new_name, new_type):
    start = next((i for i, l in enumerate(lines) if (element_header(l) or ("", ""))[1].lower() == elset.lower()), None)
    if start is None:
        raise SystemExit(f"modifyMesh: no element block for elset '{elset}'")
    end = start + 1
    while end < len(lines) and not lines[end].startswith("*"):
        end += 1
    block = []
    for l in lines[start + 1:end]:
        t = [x.strip() for x in l.split(",") if x.strip()]
        if t:
            block.append(",".join([f"{int(t[0]) + OFFSET:8d}"] + [f"{int(x):8d}" for x in t[1:]]) + "\n")
    header = re.sub(r"ELSET\s*=\s*\w+", f"ELSET={new_name}", lines[start], flags=re.I)
    header = re.sub(r"TYPE\s*=\s*\w+", f"TYPE={new_type}", header, flags=re.I)
    lines[end:end] = [header] + block


# hex8 corner -> its three edge neighbours (right-handed), hex20 midside nodes 9...20 in Abaqus order
CORNER_NBRS = ((1, 3, 4), (2, 0, 5), (3, 1, 6), (0, 2, 7), (7, 5, 0), (4, 6, 1), (5, 7, 2), (6, 4, 3))
HEX_EDGES = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))
HEX_FACES = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def scaled_jacobian(P):
    """minimum corner scaled Jacobian of the hexes in P (n, 8, 3)"""
    sj = np.full(P.shape[0], np.inf)
    for c, (a, b, d) in enumerate(CORNER_NBRS):
        e1, e2, e3 = P[:, a] - P[:, c], P[:, b] - P[:, c], P[:, d] - P[:, c]
        det = np.einsum("ij,ij->i", e1, np.cross(e2, e3))
        sj = np.minimum(sj, det / (np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1) * np.linalg.norm(e3, axis=1)))
    return sj


def smoothConcrete(lines, elset="dummy"):
    """Laplacian smoothing of the nodes of hexes with a scaled Jacobian below SJ_TARGET.

    The refinement of the Cubit mesh leaves a few distorted transition hexes (min SJ 0.0015, 35 hexes below 0.2).
    Only nodes that are NOT on the boundary of the concrete mesh move (the borehole wall, outer faces and the support
    patch stay exactly where they are; nodes that lie only on the symmetry plane z = 0 slide inside it); a node is
    moved only if the worst hex around it improves. Midside nodes of the edges that changed are reset to the edge midpoints.
    Returns the number of moved nodes. `lines` is modified in place.
    """
    nodeIdx, coords, elems, nodeLine = {}, [], [], {}
    mode = None
    for i, line in enumerate(lines):
        if line.startswith("**"):
            continue
        if line.startswith("*"):
            h = element_header(line)
            mode = "node" if line.upper().startswith("*NODE") and "OUTPUT" not in line.upper() and not line.upper().startswith("*NODE FILE") else ("elem" if h and h[1].lower() == elset.lower() else None)
            continue
        t = [x for x in line.split(",") if x.strip()]
        if mode == "node" and len(t) >= 4:
            nodeIdx[int(t[0])] = len(coords)
            nodeLine[int(t[0])] = i
            coords.append([float(v) for v in t[1:4]])
        elif mode == "elem" and len(t) == 21:
            elems.append([nodeIdx[int(v)] for v in t[1:]])
    X = np.array(coords)
    ids = np.array(list(nodeIdx.keys()))
    E = np.array(elems)                       # (nel, 20)
    C = E[:, :8]

    # boundary nodes: corner nodes of faces that belong to one hex only
    faces = np.sort(np.stack([C[:, list(f)] for f in HEX_FACES], axis=1).reshape(-1, 4), axis=1)
    _, inv, cnt = np.unique(faces, axis=0, return_inverse=True, return_counts=True)
    boundary = np.zeros(len(X), dtype=bool)
    bfaces = faces[cnt[inv.ravel()] == 1]
    boundary[bfaces.ravel()] = True
    # nodes that lie only on the symmetry plane z = 0 (no other outer face) may slide inside that plane
    onSymm = np.all(np.abs(X[bfaces][:, :, 2]) < 1e-6, axis=1)
    slide = np.zeros(len(X), dtype=bool)
    slide[bfaces[onSymm].ravel()] = True
    slide[bfaces[~onSymm].ravel()] = False
    boundary[np.setdiff1d(np.arange(len(X)), C.ravel())] = True   # midside nodes are never moved directly

    # corner-node adjacency (hex edges) and node -> hexes
    nbr = [set() for _ in range(len(X))]
    for a, b in HEX_EDGES:
        for u, v in zip(C[:, a], C[:, b]):
            nbr[u].add(v)
            nbr[v].add(u)
    nbr = [np.array(sorted(s), dtype=int) for s in nbr]
    inc = [[] for _ in range(len(X))]
    for k, row in enumerate(C):
        for n in row:
            inc[n].append(k)

    sj = scaled_jacobian(X[C])
    sj0 = sj.copy()
    moved = set()
    rng = np.random.default_rng(0)
    for sweep in range(200):
        bad = np.where(sj < SJ_TARGET)[0]
        if len(bad) == 0:
            break
        cand = set(C[bad].ravel().tolist())
        for n in list(cand):
            cand.update(nbr[n].tolist())
        changed = 0
        for n in sorted(cand):
            if boundary[n] and not slide[n]:
                continue
            ek = np.array(inc[n])
            worst = sj[ek].min()
            if worst >= SJ_TARGET and sweep > 0 and n not in set(C[bad].ravel().tolist()):
                continue
            target = X[nbr[n]].mean(axis=0)
            if slide[n]:
                target[2] = 0.0
            old = X[n].copy()
            best, bestPos = worst, None
            trials = [old + w * (target - old) for w in (1.0, 0.5, 0.25)]
            if worst < SJ_TARGET:
                # stuck in a Laplacian local optimum: small pattern-search steps (scale ~ shortest edge)
                h = 0.25 * np.linalg.norm(X[nbr[n]] - old, axis=1).min()
                for d in rng.normal(size=(12, 3)):
                    if slide[n]:
                        d[2] = 0.0
                    trials.append(old + h * d / (np.linalg.norm(d) + 1e-12))
            for pos in trials:
                X[n] = pos
                s = scaled_jacobian(X[C[ek]]).min()
                if s > best + 1e-6:
                    best, bestPos = s, X[n].copy()
            X[n] = old if bestPos is None else bestPos
            if bestPos is not None:
                sj[ek] = scaled_jacobian(X[C[ek]])
                moved.add(n)
                changed += 1
        if changed == 0:
            break

    # midside nodes of the hexes with a moved corner
    movedArr = np.zeros(len(X), dtype=bool)
    movedArr[list(moved)] = True
    for k, (a, b) in enumerate(HEX_EDGES):
        sel = movedArr[C[:, a]] | movedArr[C[:, b]]
        X[E[sel, 8 + k]] = 0.5 * (X[C[sel, a]] + X[C[sel, b]])
        movedArr[E[sel, 8 + k]] = True

    for n in np.where(movedArr)[0]:
        i = nodeLine[int(ids[n])]
        lines[i] = f"{int(ids[n]):8d}, {X[n, 0]:16.9e}, {X[n, 1]:16.9e}, {X[n, 2]:16.9e}\n"
    print(f"smoothConcrete: {len(moved)} corner nodes moved; min scaled Jacobian {sj0.min():.4f} -> {sj.min():.4f}, "
          f"hexes below {SJ_REPORT}: {int((sj0 < SJ_REPORT).sum())} -> {int((sj < SJ_REPORT).sum())}")
    return len(moved)


def check(fn, expected):
    """every element block of the written file has the expected type"""
    bad = []
    for l in open(fn):
        h = element_header(l)
        if h and expected.get(h[1].lower()) != h[0].upper():
            bad.append(l.strip())
    if bad:
        raise SystemExit(f"modifyMesh: {fn}: unexpected element types: {bad}")


os.makedirs("modified", exist_ok=True)

lines = open("concrete.inp").readlines()
smoothConcrete(lines)
copy_elset(lines, "dummy", "concrete", "U004")
retype(lines, "dummy", "C3D20R")
open("modified/concrete.inp", "w").writelines(lines)
check("modified/concrete.inp", {"dummy": "C3D20R", "concrete": "U004"})

lines = open("steel.inp").readlines()
for s in STEEL_C3D8I:
    retype(lines, s, "C3D8I")
for s in STEEL_COH:
    retype(lines, s, "COH3D8")
open("modified/steel.inp", "w").writelines(lines)
check("modified/steel.inp", {**{s: "C3D8I" for s in STEEL_C3D8I}, **{s: "COH3D8" for s in STEEL_COH}})
print("modifyMesh: modified/concrete.inp and modified/steel.inp written")
sys.exit(0)
