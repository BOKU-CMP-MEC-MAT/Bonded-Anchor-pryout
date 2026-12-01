#!/usr/bin/env python3
"""Convert a GiD post-processing pair (*.flavia.msh + *.flavia.res, ASCII) to ParaView.

Handles the FEM-DEM layout (VirtualDEM / FEM2DEM GiD output):
  * a first "virtual" MESH that only carries the global coordinates,
  * further MESH blocks (Tetrahedra, Sphere, Triangle, ...) referencing those nodes,
  * results OnGaussPoints (1 GP -> cell data) or OnNodes (-> point data),
    Scalar / Vector / Matrix, for any number of time steps.

Output: one multiblock .vtm per time step (one block per GiD mesh) and a .pvd
collection carrying the analysis times, so ParaView's time slider works.

Usage:  python gid2vtk.py case.flavia.msh case.flavia.res  out_dir
Then point [results] path of your config to  out_dir/case.pvd .
"""
import os
import re
import sys
from collections import defaultdict

import numpy as np
import vtk
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

GID2VTK = {  # (GiD ElemType, nnode) -> VTK cell type
    ("tetrahedra", 4): vtk.VTK_TETRA,
    ("tetrahedra", 10): vtk.VTK_QUADRATIC_TETRA,
    ("hexahedra", 8): vtk.VTK_HEXAHEDRON,
    ("prism", 6): vtk.VTK_WEDGE,
    ("triangle", 3): vtk.VTK_TRIANGLE,
    ("triangle", 6): vtk.VTK_QUADRATIC_TRIANGLE,
    ("quadrilateral", 4): vtk.VTK_QUAD,
    ("linear", 2): vtk.VTK_LINE,
    ("sphere", 1): vtk.VTK_VERTEX,
    ("point", 1): vtk.VTK_VERTEX,
}


def read_msh(path):
    coords = {}
    meshes = []
    cur = None
    mode = None
    with open(path, "r", errors="replace") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            low = line.lower()
            if low.startswith("mesh"):
                name = re.search(r'mesh\s+"+([^"]*)"+', line, re.I).group(1)
                etype = re.search(r"elemtype\s+(\w+)", line, re.I).group(1).lower()
                nnode = int(re.search(r"nnode\s+(\d+)", line, re.I).group(1))
                cur = {"name": name, "etype": etype, "nnode": nnode, "rows": []}
                meshes.append(cur)
                continue
            if low == "coordinates":
                mode = "coords"; continue
            if low == "elements":
                mode = "elems"; continue
            if low.startswith("end"):
                mode = None; continue
            if mode == "coords":
                p = line.split()
                coords[int(p[0])] = (float(p[1]), float(p[2]), float(p[3]))
            elif mode == "elems":
                cur["rows"].append(line.split())
    return coords, [m for m in meshes if m["rows"]]


def read_res(path):
    """Return {time: [(name, kind, location, comp_names, {id: values})]}."""
    steps = defaultdict(list)
    gp_type = {}  # GaussPoints name -> GiD element type
    with open(path, "r", errors="replace") as f:
        lines = iter(f.readlines())
    for raw in lines:
        line = raw.strip()
        mg = re.match(r'gausspoints\s+"([^"]*)"\s+elemtype\s+(\w+)', line, re.I)
        if mg:
            gp_type[mg.group(1)] = mg.group(2).lower()
            continue
        if not line.lower().startswith("result "):
            continue
        toks = re.findall(r'"[^"]*"|\S+', line)
        name = toks[1].strip('"')
        time = float(toks[3])
        kind = toks[4].lower()
        loc = toks[5].lower()
        # GiD applies a Gauss-point result only to elements of the GP set's type
        etype = gp_type.get(toks[6].strip('"')) if loc == "ongausspoints" and len(toks) > 6 else None
        comps = None
        data = {}
        for raw2 in lines:
            l2 = raw2.strip()
            low = l2.lower()
            if low.startswith("componentnames"):
                comps = [c.strip('"') for c in re.findall(r'"[^"]*"', l2)]
            elif low.startswith("values") or not l2 or l2.startswith("#"):
                continue
            elif low.startswith("end values"):
                break
            else:
                p = l2.split()
                data[int(p[0])] = [float(v) for v in p[1:]]
        steps[time].append((name, kind, loc, comps, data, etype))
    return dict(sorted(steps.items()))


def build_grid(mesh, coords, node_ids, nid2idx, pts_vtk):
    key = (mesh["etype"], mesh["nnode"])
    ctype = GID2VTK[key]
    nn = mesh["nnode"]
    rows = mesh["rows"]
    eids = np.array([int(r[0]) for r in rows], dtype=np.int64)
    conn = np.array([[nid2idx[int(v)] for v in r[1:1 + nn]] for r in rows], dtype=np.int64)
    extra = [r[1 + nn:] for r in rows]

    g = vtk.vtkUnstructuredGrid()
    g.SetPoints(pts_vtk)
    cells = np.hstack([np.full((len(rows), 1), nn, dtype=np.int64), conn]).ravel()
    ca = vtk.vtkCellArray()
    ca.SetCells(len(rows), numpy_to_vtkIdTypeArray(cells, deep=True))
    g.SetCells(ctype, ca)

    def add_cell(name, arr):
        a = numpy_to_vtk(np.ascontiguousarray(arr), deep=True)
        a.SetName(name)
        g.GetCellData().AddArray(a)

    add_cell("GiD_ElementID", eids)
    if mesh["etype"] == "sphere":
        # columns: radius[, material]
        add_cell("Radius", np.array([float(e[0]) for e in extra]))
        if extra and len(extra[0]) > 1:
            add_cell("Material", np.array([int(float(e[-1])) for e in extra], dtype=np.int32))
    elif extra and extra[0]:
        add_cell("Material", np.array([int(float(e[0])) for e in extra], dtype=np.int32))

    if ctype == vtk.VTK_TETRA:  # orientation check (GiD and VTK share the convention)
        X = np.array([coords[n] for n in node_ids])
        a, b, c, d = (X[conn[:, i]] for i in range(4))
        vol = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0
        print(f"   {mesh['name']}: {np.sum(vol < 0)} of {len(vol)} tets negatively oriented, "
              f"total volume {abs(vol).sum():.6g}")
    return g, eids


def main(msh, res, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.basename(msh).split(".")[0]
    print("reading", msh)
    coords, meshes = read_msh(msh)
    node_ids = np.array(sorted(coords), dtype=np.int64)
    nid2idx = {n: i for i, n in enumerate(node_ids)}
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.array([coords[n] for n in node_ids]), deep=True))
    print(f"   {len(node_ids)} nodes, meshes: " +
          ", ".join(f"{m['name']} ({m['etype']}, {len(m['rows'])})" for m in meshes))

    grids = []
    for m in meshes:
        g, eids = build_grid(m, coords, node_ids, nid2idx, pts)
        pid = numpy_to_vtk(node_ids, deep=True); pid.SetName("GiD_NodeID")
        g.GetPointData().AddArray(pid)
        grids.append((m["name"], g, eids, m["etype"]))

    print("reading", res)
    steps = read_res(res)
    sub = os.path.join(out_dir, base)
    os.makedirs(sub, exist_ok=True)
    pvd = ['<?xml version="1.0"?>',
           '<VTKFile type="Collection" version="0.1" byte_order="LittleEndian">',
           "  <Collection>"]
    for k, (time, results) in enumerate(steps.items()):
        mb = vtk.vtkMultiBlockDataSet()
        mb.SetNumberOfBlocks(len(grids))
        for b, (name, g0, eids, metype) in enumerate(grids):
            g = vtk.vtkUnstructuredGrid(); g.DeepCopy(g0)
            for rname, kind, loc, comps, data, etype in results:
                if loc == "ongausspoints":
                    if etype and etype != metype:
                        continue
                    ids = eids; tgt = g.GetCellData()
                else:
                    ids = node_ids; tgt = g.GetPointData()
                ncomp = len(next(iter(data.values())))
                arr = np.full((len(ids), ncomp), np.nan)
                hit = np.array([i in data for i in ids])
                if not hit.any():
                    continue
                arr[hit] = [data[i] for i in ids[hit]]
                a = numpy_to_vtk(arr if ncomp > 1 else arr[:, 0], deep=True)
                a.SetName(rname)
                if comps:
                    for c, cn in enumerate(comps[:ncomp]):
                        a.SetComponentName(c, cn)
                tgt.AddArray(a)
                if k == 0:
                    print(f"   block {name}: '{rname}' on {hit.sum()}/{len(ids)} "
                          f"{'cells' if tgt is g.GetCellData() else 'points'}")
            mb.SetBlock(b, g)
            mb.GetMetaData(b).Set(vtk.vtkCompositeDataSet.NAME(), name)
        fn = os.path.join(sub, f"{base}_{k:04d}.vtm")
        w = vtk.vtkXMLMultiBlockDataWriter()
        w.SetFileName(fn); w.SetInputData(mb); w.SetDataModeToBinary()
        w.SetCompressorTypeToZLib(); w.Write()
        pvd.append(f'    <DataSet timestep="{time:.8g}" part="0" '
                   f'file="{base}/{os.path.basename(fn)}"/>')
        print(f"   wrote step t={time:g} -> {fn}")
    pvd += ["  </Collection>", "</VTKFile>"]
    with open(os.path.join(out_dir, base + ".pvd"), "w") as f:
        f.write("\n".join(pvd) + "\n")
    print("wrote", os.path.join(out_dir, base + ".pvd"))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
