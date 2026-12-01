#!/usr/bin/env python3
"""Convert a GiD post-processing pair (*.flavia.msh + *.flavia.res, ASCII) to ParaView.

Handles the FEM-DEM layout (VirtualDEM / FEM2DEM GiD output):
  * a first "virtual" MESH that only carries the global coordinates,
  * further MESH blocks (Tetrahedra, Sphere, Triangle, ...) referencing those nodes,
  * results OnGaussPoints (1 GP -> cell data) or OnNodes (-> point data),
    Scalar / Vector / Matrix, for any number of time steps.

Output: one multiblock .vtm per time step (one block per GiD mesh) and a .pvd
collection carrying the analysis times, so ParaView's time slider works.
Each block holds only the nodes it uses. Particle meshes (Sphere / Point) are one
vertex per particle with point data  Radius, particle (= 1), GiD_ElementID and
their results, i.e. ready for the kit's  mode = "points"  layer
(field = "particle", threshold = 0.5, radius_field = "Radius").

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


def _add(fd, name, arr, comps=None):
    a = numpy_to_vtk(np.ascontiguousarray(arr), deep=True)
    a.SetName(name)
    if comps:
        for c, cn in enumerate(comps[:a.GetNumberOfComponents()]):
            a.SetComponentName(c, cn)
    fd.AddArray(a)


def build_grid(mesh, coords):
    """One grid per GiD mesh, holding only the nodes that mesh uses.

    Sphere meshes (DEM particles) become one vertex per particle, and everything
    known about a particle (radius, material, results) is stored as POINT data,
    so the kit's  mode = "points"  layer and ParaView's Glyph filter can use it."""
    ctype = GID2VTK[(mesh["etype"], mesh["nnode"])]
    nn = mesh["nnode"]
    rows = mesh["rows"]
    eids = np.array([int(r[0]) for r in rows], dtype=np.int64)
    gconn = np.array([[int(v) for v in r[1:1 + nn]] for r in rows], dtype=np.int64)
    extra = [r[1 + nn:] for r in rows]
    nids, conn = np.unique(gconn, return_inverse=True)   # local, compact node numbering
    conn = conn.reshape(gconn.shape)
    X = np.array([coords[n] for n in nids])

    g = vtk.vtkUnstructuredGrid()
    pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(X, deep=True)); g.SetPoints(pts)
    cells = np.hstack([np.full((len(rows), 1), nn, dtype=np.int64), conn]).ravel()
    ca = vtk.vtkCellArray()
    ca.SetCells(len(rows), numpy_to_vtkIdTypeArray(cells, deep=True))
    g.SetCells(ctype, ca)
    _add(g.GetPointData(), "GiD_NodeID", nids)

    particles = nn == 1
    if particles:
        # one particle per node: reorder per-element data onto the points
        order = np.empty(len(nids), dtype=np.int64); order[conn[:, 0]] = np.arange(len(rows))
        pd = g.GetPointData()
        _add(pd, "GiD_ElementID", eids[order])
        _add(pd, "particle", np.ones(len(nids)))            # flag: threshold 0.5 shows all particles
        if mesh["etype"] == "sphere" and extra and extra[0]:  # columns: radius[, material]
            _add(pd, "Radius", np.array([float(e[0]) for e in extra])[order])
            if len(extra[0]) > 1:
                _add(pd, "Material", np.array([int(float(e[-1])) for e in extra], dtype=np.int32)[order])
        eid_on = eids[order]                                 # element id carried by each point
    else:
        order = None
        _add(g.GetCellData(), "GiD_ElementID", eids)
        if extra and extra[0]:
            _add(g.GetCellData(), "Material", np.array([int(float(e[0])) for e in extra], dtype=np.int32))
        eid_on = eids

    if ctype == vtk.VTK_TETRA:  # orientation check (GiD and VTK share the convention)
        a, b, c, d = (X[conn[:, i]] for i in range(4))
        vol = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) / 6.0
        print(f"   {mesh['name']}: {np.sum(vol < 0)} of {len(vol)} tets negatively oriented, "
              f"total volume {abs(vol).sum():.6g}")
    return {"name": mesh["name"], "grid": g, "etype": mesh["etype"], "particles": particles,
            "nids": nids, "eid_on": eid_on}


def main(msh, res, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.basename(msh).split(".")[0]
    print("reading", msh)
    coords, meshes = read_msh(msh)
    print(f"   {len(coords)} nodes, meshes: " +
          ", ".join(f"{m['name']} ({m['etype']}, {len(m['rows'])})" for m in meshes))
    blocks = [build_grid(m, coords) for m in meshes]

    print("reading", res)
    steps = read_res(res)
    if not steps:                       # mesh only: still write one step
        steps = {0.0: []}
    sub = os.path.join(out_dir, base)
    os.makedirs(sub, exist_ok=True)
    pvd = ['<?xml version="1.0"?>',
           '<VTKFile type="Collection" version="0.1" byte_order="LittleEndian">',
           "  <Collection>"]
    for k, (time, results) in enumerate(steps.items()):
        mb = vtk.vtkMultiBlockDataSet()
        mb.SetNumberOfBlocks(len(blocks))
        for b, blk in enumerate(blocks):
            g = vtk.vtkUnstructuredGrid(); g.DeepCopy(blk["grid"])
            for rname, kind, loc, comps, data, etype in results:
                if loc == "ongausspoints":
                    if etype and etype != blk["etype"]:
                        continue        # GiD applies a GP result only to its element type
                    ids = blk["eid_on"]
                    tgt = g.GetPointData() if blk["particles"] else g.GetCellData()
                else:
                    ids = blk["nids"]; tgt = g.GetPointData()
                hit = np.array([i in data for i in ids])
                if not hit.any():
                    continue
                ncomp = len(next(iter(data.values())))
                arr = np.full((len(ids), ncomp), np.nan)
                arr[hit] = [data[i] for i in ids[hit]]
                _add(tgt, rname, arr if ncomp > 1 else arr[:, 0], comps)
                if k == 0:
                    print(f"   block {blk['name']}: '{rname}' on {hit.sum()}/{len(ids)} "
                          f"{'points' if tgt is g.GetPointData() else 'cells'}")
            mb.SetBlock(b, g)
            mb.GetMetaData(b).Set(vtk.vtkCompositeDataSet.NAME(), blk["name"])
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
