"""Shared machinery of the round-robin kit: config, reading any PyVista-readable result series, transformation into
the paper frame, extraction of the damage / crack geometry, the scene and the fixed camera.
Nothing in here is group specific -- everything group specific comes from the TOML config."""
import fnmatch
import glob
import os
import re
import sys

import numpy as np
import pyvista as pv

try:
    import tomllib
except ModuleNotFoundError:                      # Python < 3.11
    import tomli as tomllib

import rr_style as S


# =====================================================================================================================
# Config
# =====================================================================================================================
def load_config(path):
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    base = os.path.dirname(os.path.abspath(path))
    cfg["_base"] = base
    for key in ("benchmark", "case", "method", "group"):
        if key not in cfg:
            sys.exit(f"config {path}: missing top-level key '{key}'")
    if cfg["benchmark"] not in S.BENCHMARKS:
        sys.exit(f"benchmark must be one of {list(S.BENCHMARKS)}")
    bm = S.BENCHMARKS[cfg["benchmark"]]
    if cfg["case"] not in bm["cases"]:
        sys.exit(f"case for '{cfg['benchmark']}' must be one of {list(bm['cases'])}")
    if cfg["method"] not in S.METHODS:
        print(f"note: method '{cfg['method']}' is not one of {list(S.METHODS)}; using grey", file=sys.stderr)
    cfg.setdefault("transform", {})
    cfg.setdefault("damage", [])
    cfg.setdefault("steel", {})
    if not cfg["damage"]:
        sys.exit("config: at least one [[damage]] layer is required")
    cfg["results"]["path"] = _abs(base, cfg["results"]["path"])
    if "snapshot" in cfg["results"]:
        cfg["results"]["snapshot"] = _abs(base, cfg["results"]["snapshot"])
    if "force" in cfg:
        for k in ("file", "u_file"):
            if k in cfg["force"]:
                cfg["force"][k] = _abs(base, cfg["force"][k])
    return cfg


def _abs(base, p):
    """~ and $VARS are expanded (e.g. $RR_REPO = root of a results repository); relative = to the config."""
    if "$RR_REPO" in p or "${RR_REPO}" in p:
        if not os.environ.get("RR_REPO"):
            sys.exit("this config uses $RR_REPO: export RR_REPO=<root directory the config paths refer to>")
    p = os.path.expandvars(os.path.expanduser(p))
    return p if os.path.isabs(p) else os.path.join(base, p)


def select_results(cfg, need_series=False):
    """results.path = full time series (EnSight/.pvd/glob); results.snapshot = one frame (e.g. the repository's
    snapshot.vtm). Figures fall back to the snapshot if the series is not available locally; videos need the series."""
    res = cfg["results"]
    if os.path.exists(res["path"]) or any(ch in res["path"] for ch in "*?["):
        return res
    snap = res.get("snapshot")
    where = res.get("heavy_data", "")
    if need_series or not snap or not os.path.exists(snap):
        sys.exit(f"results not found: {res['path']}" + (f"\n  full results are stored at: {where}" if where else ""))
    t = None
    meta = os.path.join(os.path.dirname(snap), "snapshot.yaml")     # written by tools/export_snapshot.py
    if os.path.exists(meta):
        m = re.search(r"^frame_time:\s*([-+0-9.eE]+)", open(meta).read(), re.M)
        t = float(m.group(1)) if m else None
    print(f"note: full series not found locally, using the repository snapshot (one frame"
          + (f", t = {t:g}" if t is not None else "") + f"):\n      {snap}")
    return dict(res, path=snap, times=[t] if t is not None else None)


def case_spec(cfg):
    return S.BENCHMARKS[cfg["benchmark"]]["cases"][cfg["case"]]


def case_views(cfg):
    """Views of the case (a case may override those of its benchmark)."""
    return case_spec(cfg).get("views", S.BENCHMARKS[cfg["benchmark"]]["views"])


def case_window(cfg):
    return tuple(case_spec(cfg).get("window", S.BENCHMARKS[cfg["benchmark"]]["window"]))


def method_color(cfg):
    return cfg.get("color") or S.METHODS.get(cfg["method"], {}).get("color", "#555555")


def out_stem(cfg):
    g = re.sub(r"[^A-Za-z0-9]+", "", cfg["group"])
    v = f"_{cfg['variant']}" if cfg.get("variant") else ""
    return f"{cfg['method']}_{g}_{cfg['benchmark']}_{cfg['case']}{v}"


# =====================================================================================================================
# Result series: one object for .pvd / .case / .vtm / glob of files / single file
# =====================================================================================================================
def _natural(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


class Series:
    def __init__(self, spec):
        path = spec["path"]
        self.reader, self.files = None, None
        if any(ch in path for ch in "*?["):
            self.files = sorted(glob.glob(path), key=_natural)
            if not self.files:
                sys.exit(f"no files match {path}")
            t = spec.get("times")
            self.times = np.asarray(t if t is not None else range(len(self.files)), float)
            if len(self.times) != len(self.files):
                sys.exit("results.times must have one entry per file")
        else:
            if not os.path.exists(path):
                sys.exit(f"results file not found: {path}")
            self.reader = pv.get_reader(path)
            self._pick_time_set(spec.get("time_set"))
            try:
                self.times = np.asarray(self.reader.time_values, float)
            except Exception:
                self.times = np.zeros(0)
            if self.times.size == 0:
                self.times = np.asarray(spec.get("times") or [0.0], float)
        self._cache_key, self._cache = None, None

    def _pick_time_set(self, ts):
        """EnSight files can have several time sets (geometry vs. variables); take the one with the most steps."""
        r = self.reader
        if not hasattr(r, "set_active_time_set"):
            return
        if ts is not None:
            r.set_active_time_set(int(ts))
            return
        best, nbest = None, -1
        for i in range(8):
            try:
                r.set_active_time_set(i)
                n = r.number_time_points
            except Exception:
                break
            if n > nbest:
                best, nbest = i, n
        if best is not None:
            r.set_active_time_set(best)

    def __len__(self):
        return len(self.times)

    def index(self, i):
        return i % len(self)

    def read(self, i):
        i = self.index(i)
        if self._cache_key == i:
            return self._cache
        if self.files is not None:
            data = pv.read(self.files[i])
        else:
            if len(self.times) > 1:
                try:
                    self.reader.set_active_time_point(i)
                except Exception:
                    self.reader.set_active_time_value(self.times[i])
            data = self.reader.read()
        self._cache_key, self._cache = i, data
        return data


def walk_blocks(data, prefix=""):
    """Yield (name, dataset) for every leaf of a (nested) MultiBlock."""
    if isinstance(data, pv.MultiBlock):
        for i in range(data.n_blocks):
            name = data.get_block_name(i) or f"block{i}"
            blk = data[i]
            if blk is None:
                continue
            yield from walk_blocks(blk, f"{prefix}{name}/" if isinstance(blk, pv.MultiBlock) else prefix + name)
    else:
        yield prefix.rstrip("/") or "<dataset>", data


def pick_blocks(data, patterns):
    """Merge all blocks whose name matches one of the glob patterns ('' or '*' = everything)."""
    if isinstance(patterns, str):
        patterns = [patterns]
    if not isinstance(data, pv.MultiBlock):
        return data
    if not patterns or patterns == [""]:
        patterns = ["*"]
    found = [m for name, m in walk_blocks(data)
             if m is not None and m.n_cells + m.n_points > 0
             and any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(name.split("/")[-1], p) for p in patterns)]
    if not found:
        names = [n for n, _ in walk_blocks(data)]
        sys.exit(f"no block matches {patterns}. Available blocks: {names}")
    return found[0].copy() if len(found) == 1 else pv.merge(found)


# =====================================================================================================================
# Transformation into the paper frame
# =====================================================================================================================
_AX = {"x": 0, "y": 1, "z": 2}


def transform_matrix(tr):
    """4x4 matrix: new = translate + R @ (scale * old). axes = ['x','-z','y'] means new x = old x, new y = -old z ..."""
    axes = tr.get("axes", ["x", "y", "z"])
    R = np.zeros((3, 3))
    for row, a in enumerate(axes):
        a = a.strip().lower()
        sign = -1.0 if a.startswith("-") else 1.0
        R[row, _AX[a.lstrip("+-")]] = sign
    if abs(abs(np.linalg.det(R)) - 1) > 1e-9:
        sys.exit(f"transform.axes {axes} is not a permutation of x, y, z")
    M = np.eye(4)
    M[:3, :3] = R * float(tr.get("scale", 1.0))
    M[:3, 3] = np.asarray(tr.get("translate", [0, 0, 0]), float)
    return M


def to_paper_frame(mesh, cfg):
    tr = cfg["transform"]
    M = transform_matrix(tr)
    if not np.allclose(M, np.eye(4)):
        mesh = mesh.transform(M, inplace=False, transform_all_input_vectors=True)
    axes = [a.lower() for a in tr.get("mirror", [])] + (["z"] if tr.get("mirror_z", False) else [])
    for a in dict.fromkeys(axes):              # e.g. mirror = ["x", "z"] for a quarter model
        mesh = _mirror(mesh, a)
    return mesh


def _mirror(mesh, axis="z"):
    normal = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}[axis]
    ref = mesh.reflect(normal, point=(0, 0, 0), transform_all_input_vectors=True)
    if mesh.n_cells == 0:                                      # point clouds
        return pv.PolyData(np.vstack([mesh.points, ref.points])) if not mesh.point_data else _merge_points(mesh, ref)
    return mesh.merge(ref, merge_points=True)


def _merge_points(a, b):
    out = pv.PolyData(np.vstack([a.points, b.points]))
    for k in a.point_data:
        out.point_data[k] = np.concatenate([np.asarray(a.point_data[k]), np.asarray(b.point_data[k])])
    return out


def crop(mesh, bounds):
    """Keep only cells (or points) whose centre lies inside bounds (display region; cheap, no cutting)."""
    if mesh.n_points == 0:
        return mesh
    b = np.asarray(bounds, float)
    if mesh.n_cells == 0:
        p = mesh.points
        keep = np.all((p >= b[0::2]) & (p <= b[1::2]), axis=1)
        return mesh.extract_points(keep, adjacent_cells=False)
    c = mesh.cell_centers().points
    keep = np.all((c >= b[0::2] - 1e-6) & (c <= b[1::2] + 1e-6), axis=1)
    return mesh.extract_cells(np.flatnonzero(keep))


# =====================================================================================================================
# Layers
# =====================================================================================================================
def _region(mesh, layer):
    f = layer.get("region_field")
    if not f:
        return mesh
    vals = np.atleast_1d(layer["region_values"])
    if f in mesh.cell_data:
        return mesh.extract_cells(np.flatnonzero(np.isin(mesh.cell_data[f], vals)))
    if f in mesh.point_data:
        return mesh.extract_points(np.isin(mesh.point_data[f], vals), adjacent_cells=False)
    sys.exit(f"region_field '{f}' not found")


def _field_values(mesh, field, component):
    a = np.asarray(mesh[field])
    if a.ndim == 2:
        a = np.linalg.norm(a, axis=1) if component in (None, "magnitude") else a[:, int(component)]
    return a


def _half(mesh):
    """Keep z <= 0 (cut at the symmetry plane)."""
    if mesh.n_cells == 0:
        return mesh.extract_points(mesh.points[:, 2] <= 1e-9, adjacent_cells=False)
    out = mesh.clip(normal=(0, 0, 1), origin=(0, 0, 0), invert=True)
    return out.extract_surface(pass_pointid=False, pass_cellid=False) if out.n_cells else out


def damage_geometry(data, layer, cfg, half=False):
    """Return (geometry, scalar_name, clim) of one damage layer, in the paper frame, or None if nothing is damaged.
    mode = volume : continuum field on cells/points -> solid region field >= threshold (GCDP, FEM part of FEM-DEM)
    mode = cells  : polygons / interface / facet elements with field >= threshold (DCI interfaces, LDPM facets)
    mode = points : particles with field >= threshold as spheres (DEM particles, LDPM nodes)"""
    mesh = _region(pick_blocks(data, layer.get("block", "")), layer)
    field = layer["field"]
    if field not in mesh.point_data and field not in mesh.cell_data:
        sys.exit(f"damage field '{field}' not found. point_data: {list(mesh.point_data)}, cell_data: {list(mesh.cell_data)}")
    thr = float(layer.get("threshold", S.DAMAGE_THRESHOLD))
    clim = tuple(layer.get("clim", (thr, max(thr + 1e-9, S.DAMAGE_CLIM[1]))))
    comp = layer.get("component")
    name = "_rr_scalar"
    mesh.clear_field_data()
    if field in mesh.cell_data:
        mesh.cell_data[name] = _field_values(mesh, field, comp) if mesh[field].ndim > 1 else np.asarray(mesh.cell_data[field])
    else:
        mesh.point_data[name] = _field_values(mesh, field, comp)
    for k in list(mesh.point_data):
        if k not in (name, layer.get("radius_field")):
            del mesh.point_data[k]
    for k in list(mesh.cell_data):
        if k != name:
            del mesh.cell_data[k]
    mesh = to_paper_frame(mesh, cfg)
    if cfg.get("crop_to_box", True):
        mesh = crop(mesh, case_spec(cfg)["box"])
    mode = layer.get("mode", "volume")
    if mode == "volume":
        if name in mesh.cell_data:
            mesh = mesh.cell_data_to_point_data()
        if mesh.n_cells == 0 or np.nanmax(mesh.point_data[name]) < thr:
            return None, name, clim
        geo = mesh.clip_scalar(scalars=name, value=thr, invert=False)
        if half:
            geo = geo.clip(normal=(0, 0, 1), origin=(0, 0, 0), invert=True)
        geo = geo.extract_surface(pass_pointid=False, pass_cellid=False)
    elif mode == "cells":
        pref = "cell" if name in mesh.cell_data else "point"
        geo = mesh.threshold(thr, scalars=name, preference=pref)
        if geo.n_cells == 0:
            return None, name, clim
        geo = geo.extract_surface(pass_pointid=False, pass_cellid=False)
        if layer.get("tube_lines", 0) and geo.n_lines:
            geo = geo.tube(radius=float(layer["tube_lines"]))
    elif mode == "points":
        vals = mesh.point_data[name] if name in mesh.point_data else mesh.cell_data_to_point_data().point_data[name]
        keep = np.asarray(vals) >= thr
        if not keep.any():
            return None, name, clim
        pts = pv.PolyData(mesh.points[keep])
        pts.point_data[name] = np.asarray(vals)[keep]
        rf = layer.get("radius_field")
        if rf:
            if rf not in mesh.point_data:
                sys.exit(f"radius_field '{rf}' must be a point field")
            pts.point_data["_r"] = np.asarray(mesh.point_data[rf])[keep] * float(cfg["transform"].get("scale", 1.0))
            geo = pts.glyph(geom=pv.Sphere(radius=1.0, theta_resolution=12, phi_resolution=12), scale="_r", orient=False)
        else:
            r = float(layer.get("radius", 1.5))
            geo = pts.glyph(geom=pv.Sphere(radius=r, theta_resolution=12, phi_resolution=12), scale=False, orient=False)
    else:
        sys.exit(f"damage mode '{mode}' unknown (volume | cells | points)")
    if half and mode != "volume":
        geo = _half(geo)
    if geo.n_points == 0:
        return None, name, clim
    return geo, name, clim


def steel_geometry(data, cfg):
    st = cfg.get("steel", {})
    blocks = st.get("blocks", [])
    parts = []
    if blocks:
        m = _region(pick_blocks(data, blocks), st)
        for k in list(m.point_data):
            if k != st.get("warp_field"):
                del m.point_data[k]
        m.cell_data.clear()
        m = to_paper_frame(m, cfg)
        if st.get("warp_field"):
            m = m.warp_by_vector(st["warp_field"], factor=float(st.get("warp_factor", 1.0)))
        parts.append(m.extract_surface(pass_pointid=False, pass_cellid=False))
    if st.get("reference", not blocks) and case_spec(cfg)["reference_steel"]:
        parts.append(reference_steel(case_spec(cfg)))
    return pv.merge(parts) if parts else None


def reference_steel(spec):
    """Idealised anchor/washer/nut (/plate) of the specification, for models without explicit steel parts."""
    meshes = []
    for item in spec["reference_steel"]:
        kind = item[0]
        if kind == "cyl":
            _, c, d, r, h = item
            meshes.append(pv.Cylinder(center=c, direction=d, radius=r, height=h, resolution=48))
        elif kind == "hex":
            _, c, d, r, h = item
            meshes.append(pv.Cylinder(center=c, direction=d, radius=r, height=h, resolution=6))
        elif kind == "box":
            meshes.append(pv.Box(bounds=item[1]))
    return pv.merge([m.triangulate() for m in meshes]).extract_surface()


# =====================================================================================================================
# Scene and camera
# =====================================================================================================================
class Scene:
    """Off-screen plotter with the standard look; update(data) swaps the damage and steel actors."""

    def __init__(self, cfg, window, view="iso"):
        self.cfg, self.spec, self.window, self.view = cfg, case_spec(cfg), tuple(window), view
        self.pl = pv.Plotter(off_screen=True, window_size=list(self.window))
        self.pl.set_background(S.BACKGROUND)
        try:
            self.pl.enable_anti_aliasing("ssaa")
        except Exception:
            pass
        self.half = case_views(cfg)[view].get("half", False)
        box = list(self.spec["box"])
        if self.half:
            box[5] = 0.0
        env = self.spec.get("envelope")
        if env and env.get("kind") == "cylinder":              # axis along y
            r, y0, y1 = float(env["radius"]), box[2], box[3]
            body = pv.Cylinder(center=(0, 0.5 * (y0 + y1), 0), direction=(0, 1, 0), radius=r, height=y1 - y0,
                               resolution=120)
            if self.half:
                body = body.clip(normal=(0, 0, 1), origin=(0, 0, 0), invert=True)
            self.pl.add_mesh(body, smooth_shading=True, **S.CONCRETE_BOX)
            for y in (y0, y1):
                rim = pv.Circle(radius=r, resolution=120).rotate_x(90, inplace=False).translate((0, y, 0), inplace=False)
                self.pl.add_mesh(rim.extract_feature_edges(boundary_edges=True, feature_edges=False,
                                                           manifold_edges=False), **S.CONCRETE_OUTLINE)
        else:
            self.pl.add_mesh(pv.Box(bounds=box), **S.CONCRETE_BOX)
            self.pl.add_mesh(pv.Box(bounds=box).outline(), **S.CONCRETE_OUTLINE)
        # supports of the test set-up ([supports] draw = false if the group's own steel parts already contain them)
        if self.spec.get("supports") and cfg.get("supports", {}).get("draw", True):
            sup = [pv.Box(bounds=item[1]) for item in self.spec["supports"] if item[0] == "box"
                   and not (self.half and item[1][4] >= 0.0)]
            if sup:
                self.pl.add_mesh(pv.merge(sup), name="supports", **S.SUPPORT)
        self.camera = fit_camera(cfg, view, self.window)
        apply_camera(self.pl, self.camera)

    def update(self, data, log=True):
        n_dmg = 0
        for k, layer in enumerate(self.cfg["damage"]):
            geo, name, clim = damage_geometry(data, layer, self.cfg, half=self.half)
            self.pl.remove_actor(f"dmg{k}")
            if geo is not None:
                n_dmg += geo.n_cells
                self.pl.add_mesh(geo, scalars=name, clim=clim, cmap=S.DAMAGE_CMAP, show_scalar_bar=False,
                                 name=f"dmg{k}", opacity=float(layer.get("opacity", 1.0)), **S.DAMAGE_SURF)
        steel = steel_geometry(data, self.cfg)
        if steel is not None and self.half:
            steel = _half(steel)
        self.pl.remove_actor("steel")
        if steel is not None:
            op = float(self.cfg["steel"].get("opacity", S.STEEL_OPACITY[self.cfg["benchmark"]]))
            self.pl.add_mesh(steel, opacity=op, name="steel", **S.STEEL)
        if log:
            print(f"  damaged surface cells: {n_dmg}")
        return n_dmg

    def screenshot(self, azimuth=0.0):
        apply_camera(self.pl, self.camera, azimuth)
        self.pl.render()                       # camera-only changes are not rendered by screenshot() itself
        return self.pl.screenshot(return_img=True)

    def crop_box(self, pad=12):
        """Pixel rectangle of the reference extent (independent of the data -> identical for every group)."""
        return projected_bbox(self.spec["extent"], self.camera, self.window, pad)


def _basis(direction, up):
    d = np.asarray(direction, float)
    d /= np.linalg.norm(d)
    u = np.asarray(up, float)
    u = u - np.dot(u, d) * d
    u /= np.linalg.norm(u)
    right = np.cross(-d, u)
    return d, u, right


def _corners(b):
    return np.array([[x, y, z] for x in b[0:2] for y in b[2:4] for z in b[4:6]], float)


def fit_camera(cfg, view, window):
    """Parallel projection that fits the reference extent of the case into the window (deterministic)."""
    views = case_views(cfg)
    if view not in views:
        sys.exit(f"view must be one of {list(views)}")
    v = views[view]
    d, u, r = _basis(v["direction"], v["up"])
    P = _corners(case_spec(cfg)["extent"])
    sx, sy = P @ r, P @ u
    cx, cy = 0.5 * (sx.min() + sx.max()), 0.5 * (sy.min() + sy.max())
    W, H = window
    half_h = 0.5 * (sy.max() - sy.min())
    half_w = 0.5 * (sx.max() - sx.min())
    scale = S.FIT_MARGIN * max(half_h, half_w * H / W)
    focal = cx * r + cy * u                       # + any multiple of d (parallel projection)
    return dict(direction=d, up=u, focal=focal, scale=scale)


def apply_camera(pl, cam, azimuth=0.0):
    d = np.asarray(cam["direction"])
    if azimuth:
        a = np.radians(azimuth)
        Ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
        d = Ry @ d
    up = cam["up"] if not azimuth else np.array([0.0, 1.0, 0.0]) if abs(d[1]) < 0.99 else cam["up"]
    f = np.asarray(cam["focal"])
    pl.camera.parallel_projection = True
    pl.camera.focal_point = tuple(f)
    pl.camera.position = tuple(f + S.CAMERA_DISTANCE * d)
    pl.camera.up = tuple(up)
    pl.camera.parallel_scale = cam["scale"]
    pl.camera.clipping_range = (1.0, 4 * S.CAMERA_DISTANCE)


def projected_bbox(extent, cam, window, pad):
    d, u, r = _basis(cam["direction"], cam["up"])
    W, H = window
    P = _corners(extent) - cam["focal"]
    px = W / 2 + (P @ r) / cam["scale"] * H / 2
    py = H / 2 - (P @ u) / cam["scale"] * H / 2
    x0, x1 = int(max(px.min() - pad, 0)), int(min(px.max() + pad, W))
    y0, y1 = int(max(py.min() - pad, 0)), int(min(py.max() + pad, H))
    return x0, y0, x1, y1


# =====================================================================================================================
# Force-displacement
# =====================================================================================================================
def read_force(cfg):
    """Return dict(t, u [mm], F [kN, total]) from the [force] section; t is None if no time column is given."""
    fc = cfg.get("force")
    if not fc:
        return None

    def table(path, cols):
        import pandas as pd
        kw = dict(sep=fc.get("delimiter", None), engine="python", comment=fc.get("comment", "#"))
        if fc.get("header", True):
            df = pd.read_csv(path, **kw)
            df.columns = [str(c).strip() for c in df.columns]
            get = lambda c: df[c].to_numpy(float) if isinstance(c, str) else df.iloc[:, int(c)].to_numpy(float)
        else:
            df = pd.read_csv(path, header=None, **kw)
            get = lambda c: df.iloc[:, int(c)].to_numpy(float)
        return [get(c) if c is not None else None for c in cols]

    t, F = table(fc["file"], [fc.get("time_col"), fc["F_col"]])
    if "u_file" in fc:                                    # displacement in a separate file (time, u)
        tu, uu = table(fc["u_file"], [fc["u_time_col"], fc["u_col"]])
        u = np.interp(t, tu, uu)
    elif "u_col" in fc:
        (u,) = table(fc["file"], [fc["u_col"]])
    elif "u_per_time" in fc:
        u = t * float(fc["u_per_time"])
    else:
        sys.exit("[force]: give u_col, or u_file, or u_per_time")
    u = u * float(fc.get("u_factor", 1.0))
    F = F * float(fc.get("F_factor", 1.0))
    if fc.get("abs", False):                              # |U|, |RF| as in the paper scripts
        u, F = np.abs(u), np.abs(F)
    if "t_scale" in fc and t is not None:
        t = t * float(fc["t_scale"])
    x, y = to_plot_units(cfg, u, F)
    return dict(t=t, u=u, F=F, x=x, y=y)


def curve_kind(cfg_or_spec):
    spec = cfg_or_spec if "box" in cfg_or_spec else case_spec(cfg_or_spec)
    return spec.get("curve", "force_displacement")


def to_plot_units(cfg, u, F):
    """x, y of the 2D plots from the [force] columns:
    force_displacement: u [mm], F [kN];  f_cmod: CMOD [mm], F [kN];
    stress_strain: input = "force_displacement" (default): u = shortening over the base length L [mm], F = total load
                   [kN] -> strain = u / L [permille], stress = F / A [MPa] (nominal A of the specimen).
                   L = [force] base_length, default of the specimen: cube 150 mm (platen to platen), cylinder 100 mm
                   at mid-height (as measured in the experiments);
                   input = "stress_strain": u_col = strain, F_col = stress, converted by u_factor to permille and by
                   F_factor to MPa."""
    spec = case_spec(cfg)
    if curve_kind(spec) != "stress_strain":
        return u, F
    if cfg.get("force", {}).get("input", "force_displacement") == "stress_strain":
        return u, F
    L = base_length(cfg)
    return u / L * 1000.0, F * 1000.0 / spec["area"]


_warned_base = set()


def base_length(cfg):
    """Length [mm] over which the shortening of a compression specimen is measured ([force] base_length, else the
    specimen default). Warns once if it differs from the base length of the experiments."""
    spec = case_spec(cfg)
    default = spec.get("base_length", spec["height"])
    L = float(cfg.get("force", {}).get("base_length", default))
    key = (cfg.get("method"), cfg.get("case"), L)
    if abs(L - default) > 1e-9 and key not in _warned_base:
        _warned_base.add(key)
        print(f"WARNING: {cfg.get('case')}: strain over base_length = {L:g} mm; the experiments measure over "
              f"{default:g} mm. The curve is not comparable with the tests.")
    return L


def step_displacements(cfg, series, force):
    """Displacement of the loading point at each result step."""
    fc = cfg.get("force", {})
    t = series.times
    if "step_u" in cfg["results"]:            # loading-point displacement (CMOD, shortening) of each step, as u_col
        u = np.asarray(cfg["results"]["step_u"], float)
        return to_plot_units(cfg, u, np.zeros_like(u))[0]
    if force is not None and force["t"] is not None:
        return np.interp(t, force["t"], force["x"])
    if "u_per_time" in fc:
        u = t * float(fc["u_per_time"]) * float(fc.get("u_factor", 1.0))
        return to_plot_units(cfg, u, np.zeros_like(u))[0]
    return np.linspace(0, case_spec(cfg)["u_end"], len(t))


# =====================================================================================================================
# Experimental reference of the 2D plots
# =====================================================================================================================
_EXP_CACHE = {}


def experiment(spec):
    """Measured curves of a calibration test, read from the files the paper uses (rr_style.CALIBRATION_SOURCE):
    dict(tests=[(x, y), ...], mean=(x, y) or None, peak=<dashed line: mean of the test peaks>, peaks=[...], style=<line style of the tests>)
    compression: wide CSV (strain -> permille, stress MPa), mean = its MEAN columns, peak = max of the mean curve;
    tpb: raw xlsx (CMOD mm, F N -> kN), no mean curve, peak = mean of the peak loads."""
    e = spec["exp"]
    key = e.get("csv") or e.get("xlsx")
    if key in _EXP_CACHE:
        return _EXP_CACHE[key]
    import pandas as pd
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), S.CALIBRATION_SOURCE)
    path = os.path.join(src, key)
    if not os.path.exists(path):
        sys.exit(f"experimental data not found: {path}\n  (the kit must stay in shared/ next to Calibration_concrete_Edgebreakout)")
    if e["source"] == "compression":
        d = pd.read_csv(path)
        names = [c[:-2] for c in d.columns if c.endswith("_X") and c != "MEAN_X"]
        tests = [(d[f"{n}_X"].dropna().to_numpy() * 1000, d[f"{n}_Y"].dropna().to_numpy()) for n in names]
        mean = (d["MEAN_X"].dropna().to_numpy() * 1000, d["MEAN_Y"].dropna().to_numpy())
        peaks = [float(y.max()) for _, y in tests]
        out = dict(tests=tests, mean=mean, peak=float(np.mean(peaks)), peaks=peaks, style=S.EXP_TESTS["compression"])
    else:
        sheets = pd.read_excel(path, sheet_name=None, header=None, skiprows=6)
        tests = []
        for v in sheets.values():
            v = v.apply(pd.to_numeric, errors="coerce").dropna()
            tests.append((v[0].to_numpy(), v[1].to_numpy() / 1000))
        peaks = [float(y.max()) for _, y in tests]
        out = dict(tests=tests, mean=None, peak=float(np.mean(peaks)), peaks=peaks, style=S.EXP_TESTS["tpb"])
    _EXP_CACHE[key] = out
    return out


def draw_experiment(ax, spec, part="all", lw_scale=1.0, label_tests="Individual tests"):
    """Experimental reference in the look of the paper. Anchors: mean +- std band of F_max; calibration tests:
    part "curves" = individual curves + mean curve, part "lines" = dashed line at the mean of the test peaks with the
    +-1 std band (the same look as the anchors). The paper draws the curves, then the models, then the lines (order of the layers)."""
    if spec.get("kind") != "specimen":
        if part in ("all", "curves"):
            e = spec["exp"]
            ax.axhspan(e["mean"] - e["std"], e["mean"] + e["std"], **S.EXP_BAND)
            ax.axhline(e["mean"], **S.EXP_MEAN)
        return
    ex = experiment(spec)
    if part in ("all", "curves"):
        st = dict(ex["style"], lw=ex["style"]["lw"] * lw_scale)
        for k, (x, y) in enumerate(ex["tests"]):
            ax.plot(x, y, **st, label=label_tests if k == 0 else None)
        if ex["mean"] is not None:
            ax.plot(*ex["mean"], **dict(S.EXP_MEAN_CURVE, lw=S.EXP_MEAN_CURVE["lw"] * lw_scale), label="Mean")
    if part in ("all", "lines"):
        sd = float(np.std(ex["peaks"], ddof=1))
        ax.axhspan(ex["peak"] - sd, ex["peak"] + sd, **dict(S.EXP_BAND, zorder=0))
        ax.axhline(ex["peak"], **S.EXP_PEAK_LINE)


def exp_peak(spec):
    """(mean, std) of the experimental peak in the units of the plot."""
    if spec.get("kind") != "specimen":
        return spec["exp"]["mean"], spec["exp"]["std"]
    p = experiment(spec)["peaks"]
    return float(np.mean(p)), float(np.std(p, ddof=1))
