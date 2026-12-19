"""Rebuild the rover and historical regression models from the raw downloads.

Run from the repo root:  .venv/bin/python -I .local/objects/prepare.py [case ...]

Reads  .local/objects/<case>/raw/*   (untrusted downloads; parsed as data only)
Writes .local/objects/<case>/model.stl, SOURCE.md and preview.png. INDEX.md is curated separately.

Output convention: binary STL, metres, Z up, min z = 0, XY bounding-box centre at the origin.
Needs trimesh + open3d from the repo .venv, and DracoPy (for the Draco-compressed NASA glb files)
installed with:  uv pip install --python .venv/bin/python --target .local/objects/.pydeps DracoPy
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / ".pydeps"))  # -I drops the script dir; DracoPy lives here

import numpy as np
import open3d as o3d
import trimesh

DOWNLOADED = "2026-12-17"
NASA_REPO = "https://github.com/nasa/NASA-3D-Resources"
NASA_SHA = "11ebb4ee043715aefbba6aeec8a61746fad67fa7"
NASA_LICENCE = ("NASA 3D Resources: the repo README says the assets are \"free and without copyright\"; "
                "use follows NASA media usage guidelines (https://www.nasa.gov/nasa-brand-center/images-and-media). "
                "Not a CC licence; no NASA endorsement implied.")
KHRONOS_SHA = "6927e3f720516e33929f0361d564a2c075f4b3d2"

# Y-up (glTF) -> Z-up: rotate +90 deg about X, (x, y, z) -> (x, -z, y)
Y_TO_Z = trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0])

# Rocket: height chosen so the widest horizontal extent (cable trays included) stays under 4.5 m
ROCKET_HEIGHT_M = 27.0
ROCKET_KEEP_RADIUS = 10.5   # raw units; SRB centrelines sit at 12.4, core trays at <= 8.6
# Vehicle group layout: (raw file, yaw deg, x, y) in metres, before final recentring
VEHICLE_LAYOUT = [
    ("Space_Exploration_Vehicle.glb", 0, 4.0, 0.0),
    ("CarConcept.glb", 0, 4.0 + 2.02 + 0.40 + 1.27, -0.5),   # 0.40 m nominal gap beside the SEV
    ("CarConcept.glb", 90, -8.5, -5.0),
    ("covered_car_1k.gltf", 90, -8.5, 5.0),
]
# Mast (generated)
MAST = dict(height=18.0, face=0.50, leg_d=0.048, brace_d=0.022, bay=0.60,
            guy_top=17.4, guy_radius=9.0, guy_diams_mm=(6, 8, 10, 12), sides=16, wire_sides=8)


# ---------------------------------------------------------------- helpers
def load_scene(path, y_up):
    s = trimesh.load(str(path), force="scene")
    m = s.dump(concatenate=True)
    m = trimesh.Trimesh(m.vertices, m.faces, process=False)
    if y_up:
        m.apply_transform(Y_TO_Z)
    return m


def clean(m):
    n0 = len(m.faces)
    m.merge_vertices()
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    return m, n0 - len(m.faces)


def place(m):
    lo, hi = m.bounds
    m.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return m


def components(m):
    om = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(m.vertices), o3d.utility.Vector3iVector(m.faces))
    return np.asarray(om.cluster_connected_triangles()[0])


def cap_open_loops(m):
    """Fan-fill every boundary loop (edges used by one face). Returns number of loops capped."""
    e = m.edges_sorted
    u, ct = np.unique(e, axis=0, return_counts=True)
    b = u[ct == 1]
    if len(b) == 0:
        return 0
    adj = {}
    for a, c in b:
        adj.setdefault(a, []).append(c)
        adj.setdefault(c, []).append(a)
    seen, loops = set(), []
    for start in adj:
        if start in seen:
            continue
        loop, prev, cur = [start], None, start
        seen.add(start)
        while True:
            nxt = [v for v in adj[cur] if v != prev and v not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            loop.append(cur)
            seen.add(cur)
        loops.append(loop)
    V, F = list(m.vertices), list(m.faces)
    directed = {(int(f[i]), int(f[(i + 1) % 3])) for f in m.faces for i in range(3)}
    for loop in loops:
        c = m.vertices[loop].mean(0)
        ci = len(V)
        V.append(c)
        for i in range(len(loop)):
            a, b = int(loop[i]), int(loop[(i + 1) % len(loop)])
            # the cap must run each boundary edge opposite to its neighbour face, keeping winding consistent
            F.append([b, a, ci] if (a, b) in directed else [a, b, ci])
    out = trimesh.Trimesh(np.array(V), np.array(F), process=False)
    m.vertices, m.faces = out.vertices, out.faces
    return len(loops)


def cylinder(p0, p1, d, sides, segments=1):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    L = np.linalg.norm(p1 - p0)
    c = trimesh.creation.cylinder(radius=d / 2, height=L, sections=sides)
    if segments > 1:  # split long thin wires lengthwise so triangles stay sane
        c = trimesh.creation.cylinder(radius=d / 2, segment=[[0, 0, -L / 2], [0, 0, L / 2]], sections=sides)
        c = c.subdivide_to_size(max_edge=L / segments, max_iter=12)
    T = trimesh.geometry.align_vectors([0, 0, 1], (p1 - p0) / L)
    T[:3, 3] = (p0 + p1) / 2
    c.apply_transform(T)
    return c


def dish(diam, depth, thick, sides=48, rings=12):
    """Closed parabolic dish shell (front and back surfaces + rim), axis +Z, vertex at origin."""
    r = np.linspace(0, diam / 2, rings + 1)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    R, A = np.meshgrid(r, a, indexing="ij")
    k = depth / (diam / 2) ** 2
    front = np.stack([R * np.cos(A), R * np.sin(A), k * R ** 2], -1).reshape(-1, 3)
    back = front - [0, 0, thick]
    V = np.vstack([front, back])
    n = len(front)
    F = []
    idx = lambda i, j: i * sides + (j % sides)
    for i in range(rings):
        for j in range(sides):
            q = [idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)]
            F += [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
            F += [[q[0] + n, q[2] + n, q[1] + n], [q[0] + n, q[3] + n, q[2] + n]]
    for j in range(sides):
        a0, a1 = idx(rings, j), idx(rings, j + 1)
        F += [[a0, a0 + n, a1 + n], [a0, a1 + n, a1]]
    return trimesh.Trimesh(V, np.array(F), process=True)


# ---------------------------------------------------------------- cases
def concave_machine(d):
    raw = d / "raw" / "Mars_2020_Perseverance_Rover.glb"
    m = load_scene(raw, y_up=True)
    return m, 1.0, []


def small_part(d):
    m = load_scene(d / "raw" / "drill_press_01_1k.gltf", y_up=True)
    return m, 1.0, ["Textures not downloaded; geometry only."]


def vehicle_group(d):
    parts, notes = [], []
    for f, yaw, x, y in VEHICLE_LAYOUT:
        v = load_scene(d / "raw" / f, y_up=True)
        v, _ = clean(v)
        lo, hi = v.bounds
        v.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
        v.apply_transform(trimesh.transformations.rotation_matrix(np.radians(yaw), [0, 0, 1]))
        v.apply_translation([x, y, 0])
        parts.append(v)
        notes.append(f"{f}: yaw {yaw} deg, centre ({x:.2f}, {y:.2f}) m before recentring, "
                     f"footprint {v.extents[0]:.2f} x {v.extents[1]:.2f} m, height {v.extents[2]:.2f} m, {len(v.faces)} tris")
    # nearest approach between each pair (sampled surface points -> exact distance to the other mesh)
    gaps = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            sc = o3d.t.geometry.RaycastingScene()
            sc.add_triangles(o3d.core.Tensor(parts[j].vertices.astype(np.float32)),
                             o3d.core.Tensor(parts[j].faces.astype(np.uint32)))
            pts = np.vstack([parts[i].vertices, parts[i].sample(20000, seed=0)]).astype(np.float32)
            gaps.append((i, j, float(sc.compute_distance(o3d.core.Tensor(pts)).numpy().min())))
    notes.append("Layout guarantee: bounding boxes are separated by at least 0.40 m (SEV to the first CarConcept); the other pairs are metres apart.")
    notes.append("Pairwise sampled surface gaps (m; vertices + 20k seeded surface samples against the exact other mesh, so an upper bound on the true gap): " + ", ".join(f"{i}-{j} {g:.3f}" for i, j, g in gaps))
    m = trimesh.util.concatenate(parts)
    return m, 1.0, notes


def rocket_stage_wall(d):
    m = trimesh.load(str(d / "raw" / "sls_block1.stl"))  # already Z up
    m.merge_vertices()
    lab = components(m)
    cnt = np.bincount(lab)
    big = int(np.argmax(cnt))
    bv = m.vertices[np.unique(m.faces[lab == big])]
    ztop, big_xy = bv[:, 2].max(), (bv.max(0) - bv.min(0))[:2].max()
    keep, dropped = [], []
    for k in range(len(cnt)):
        v = m.vertices[np.unique(m.faces[lab == k])]
        lo, hi = v.min(0), v.max(0)
        r = np.hypot(*((lo + hi) / 2)[:2])
        if r < ROCKET_KEEP_RADIUS and hi[2] <= ztop + 1e-6 and (hi - lo)[:2].max() <= 1.2 * big_xy:
            keep.append(k)
        else:
            dropped.append(k)
    m = m.submesh([np.isin(lab, keep)], append=True)
    m.merge_vertices()
    loops = cap_open_loops(m)
    scale = ROCKET_HEIGHT_M / m.extents[2]
    m.apply_scale(scale)
    notes = [f"Kept {len(keep)} of {len(cnt)} connected components: the core stage with its interstage adapter, "
             "4 engines, cable trays and brackets. Dropped the two boosters, their struts, the upper stack "
             "(upper stage + crew capsule + escape tower) and the display base plate.",
             f"Capped {loops} open boundary loop(s) (the open top ring of the adapter) with a triangle fan.",
             "Raw units are not stated; the raw full stack is 198.7 units tall versus about 98 m for the real "
             "vehicle, so the raw unit is about 0.5 m. Scale was set from the target height instead.",
             f"This is a scaled-down stand-in: a real SLS core stage is about 65 m x 8.4 m; here it is "
             f"{ROCKET_HEIGHT_M} m tall."]
    return m, scale, notes


def mast_guyed(d):
    P = MAST
    h, w, s = P["height"], P["face"], P["sides"]
    parts = []
    corners = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]]) * w / 2
    for cx, cy in corners:  # legs
        parts.append(cylinder([cx, cy, 0.15], [cx, cy, h], P["leg_d"], s))
    nb = int(round((h - 0.15) / P["bay"]))
    zs = np.linspace(0.15, h, nb + 1)
    for i in range(nb):  # horizontals + one diagonal per face per bay (alternating)
        for f in range(4):
            a, b = corners[f], corners[(f + 1) % 4]
            parts.append(cylinder([*a, zs[i]], [*b, zs[i]], P["brace_d"], s))
            if i % 2 == 0:
                parts.append(cylinder([*a, zs[i]], [*b, zs[i + 1]], P["brace_d"], s))
            else:
                parts.append(cylinder([*b, zs[i]], [*a, zs[i + 1]], P["brace_d"], s))
    for f in range(4):
        a, b = corners[f], corners[(f + 1) % 4]
        parts.append(cylinder([*a, h], [*b, h], P["brace_d"], s))
    base = trimesh.creation.box([1.0, 1.0, 0.15]); base.apply_translation([0, 0, 0.075]); parts.append(base)
    # antennas
    for z, yaw, dia in [(15.5, 30, 1.2), (12.0, 200, 0.9), (8.0, 110, 0.6)]:
        dd = dish(dia, dia * 0.18, 0.02)
        dd.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))  # axis -> +X
        dd.apply_translation([w / 2 + 0.35, 0, 0])
        dd.apply_transform(trimesh.transformations.rotation_matrix(np.radians(yaw), [0, 0, 1]))
        dd.apply_translation([0, 0, z])
        parts.append(dd)
        arm_dir = np.array([np.cos(np.radians(yaw)), np.sin(np.radians(yaw)), 0])
        parts.append(cylinder([0, 0, z] + arm_dir * w * 0.3, [0, 0, z] + arm_dir * (w / 2 + 0.33), 0.06, s))
    for k in range(3):  # sector panel antennas near the top
        yaw = np.radians(60 + 120 * k)
        pnl = trimesh.creation.box([0.12, 0.30, 1.3])
        pnl.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 0, 1]))
        u = np.array([np.cos(yaw), np.sin(yaw), 0])
        pnl.apply_translation(u * (w / 2 + 0.30) + [0, 0, h - 1.0])
        parts.append(pnl)
        parts.append(cylinder(u * (w / 2) + [0, 0, h - 1.0], u * (w / 2 + 0.24) + [0, 0, h - 1.0], 0.04, s))
    parts.append(cylinder([0, 0, h], [0, 0, h + 2.5], 0.03, s))  # top whip
    parts.append(cylinder([0, 0, h], [0, 0, h + 0.1], 0.20, s))
    for k in range(4):  # side dipoles, thin features
        z = 4.0 + 3.0 * k
        yaw = np.radians(45 + 90 * k)
        u = np.array([np.cos(yaw), np.sin(yaw), 0])
        p = u * (w / 2 + 0.25) + [0, 0, z]
        parts.append(cylinder(u * (w / 2) + [0, 0, z], p, 0.025, s))
        parts.append(cylinder(p - [0, 0, 0.8], p + [0, 0, 0.8], 0.012, s))
    # guy wires: diagonal directions so they bisect the faces; one diameter each
    notes = []
    for k, dmm in enumerate(P["guy_diams_mm"]):
        yaw = np.radians(45 + 90 * k)
        u = np.array([np.cos(yaw), np.sin(yaw), 0])
        top = u * (w / 2 * np.sqrt(2)) + [0, 0, P["guy_top"]]
        anchor = u * P["guy_radius"]
        parts.append(cylinder(anchor + [0, 0, 0.05], top, dmm / 1000, P["wire_sides"], segments=40))
        plate = trimesh.creation.box([0.25, 0.25, 0.05]); plate.apply_translation(anchor + [0, 0, 0.025]); parts.append(plate)
        parts.append(cylinder(anchor + [0, 0, 0.05], anchor + (top - anchor) / np.linalg.norm(top - anchor) * 0.4 + [0, 0, 0.05], 0.03, s))
        w_ = parts[-3]
        a0 = anchor + [0, 0, 0.05]; v_ = w_.vertices - a0; d_ = (top - a0) / np.linalg.norm(top - a0)
        meas = 2 * np.linalg.norm(v_ - np.outer(v_ @ d_, d_), axis=1).max() * 1000
        assert w_.is_watertight and abs(meas - dmm) < 0.01, (dmm, meas)
        notes.append(f"Guy wire {k + 1}: {dmm} mm diameter (checked: closed, vertex diameter {meas:.2f} mm, {len(w_.faces)} tris; an 8-sided section is about 7.6% narrower across flats), {P['wire_sides']}-sided closed cylinder, from {np.round(anchor[:2], 2).tolist()} m on the floor to {P['guy_top']} m on the mast, length {np.linalg.norm(top - anchor):.2f} m.")
    m = trimesh.util.concatenate(parts)
    notes = [f"Generated by prepare.py (deterministic, no randomness). Square lattice mast {h} m, face {w} m, legs {P['leg_d']*1000:.0f} mm, bracing {P['brace_d']*1000:.0f} mm, bay {P['bay']} m; "
             "3 parabolic dishes (1.2, 0.9, 0.6 m), 3 sector panels, 4 side dipoles (12 mm elements), a 2.5 m top whip (30 mm)."] + notes + [
             "Members are separate overlapping closed cylinders, not a boolean union, so the mesh is not watertight as a whole.",
             "The XY centre is the bounding-box centre; the four guys are symmetric, so it coincides with the mast axis."]
    return m, 1.0, notes


CASES = {
    "concave-machine": dict(fn=concave_machine, target="about 3-10 m",
        what="Mars 2020 Perseverance rover: rocker-bogie, belly, arm and mast cavities",
        url=f"{NASA_REPO}/tree/{NASA_SHA}/3D%20Models/Mars%202020%20Perseverance%20Rover",
        file="3D Models/Mars 2020 Perseverance Rover/Mars 2020 Perseverance Rover.glb",
        author="NASA 3D Resources; the folder names no author (JPL origin is inferred, not stated)", licence=NASA_LICENCE,
        fmt="glTF binary with KHR_draco_mesh_compression, Y up, metres (glTF convention); about real size (rover is about 3 m long)"),
    "mast-guyed": dict(fn=mast_guyed, target="15-22 m tall; guys 6-12 mm",
        what="Generated square lattice mast, dishes, panels, dipoles, whip, 4 guy wires (6/8/10/12 mm)",
        url="generated (no download)", file="prepare.py: mast_guyed()", author="generated by Claude for this repo",
        licence="generated; no third-party rights", fmt="procedural trimesh primitives in metres, Z up"),
    "vehicle-group": dict(fn=vehicle_group, target="about 20 x 12 m footprint",
        what="4 separate vehicles: NASA Space Exploration Vehicle, 2 x Khronos CarConcept, Poly Haven covered car",
        url=(f"{NASA_REPO}/tree/{NASA_SHA}/3D%20Models/Space%20Exploration%20Vehicle ; "
             f"https://github.com/KhronosGroup/glTF-Sample-Assets/tree/{KHRONOS_SHA}/Models/CarConcept ; "
             "https://polyhaven.com/a/covered_car"),
        file="Space_Exploration_Vehicle.glb ; CarConcept/glTF-Binary/CarConcept.glb ; covered_car_1k.gltf + covered_car.bin (textures not downloaded)",
        author=("SEV: NASA 3D Resources (no per-model author stated) ; CarConcept: Eric Chadwick, owner Darmstadt Graphics Group GmbH, "
                "derived from a public-domain (CC0) Sketchfab model by Unity Fan ; covered_car: MP (Poly Haven)"),
        licence=(f"SEV: {NASA_LICENCE} ; CarConcept: CC-BY-4.0 (attribution: Eric Chadwick / Darmstadt Graphics Group GmbH; "
                 "the Khronos and 3D Commerce logos in its textures are trademarks and are not used) ; covered_car: CC0"),
        fmt="glTF (binary and text), Y up, metres; SEV Draco-compressed; all about real size"),
    "rocket-stage-wall": dict(fn=rocket_stage_wall, target="26-29 m tall, < 4.5 m diameter",
        what="SLS Block 1 core stage (with engines and interstage adapter) cut from a full-stack model, scaled down",
        url=f"{NASA_REPO}/tree/{NASA_SHA}/3D%20Printing/Space%20Launch%20System%20(SLS)%20Block%201",
        file="3D Printing/Space Launch System (SLS) Block 1/Space Launch System (SLS) Block 1.stl (renamed raw/sls_block1.stl)",
        author="third-party contributor to NASA 3D Resources (folder readme is signed only \"Note from the Author\")",
        licence=NASA_LICENCE, fmt="binary STL (3ds Max STLEXP header), Z up, units not stated (about 0.5 m per unit)"),
    "small-part": dict(fn=small_part, target="about 0.8-1.2 m",
        what="Bench drill press, real size",
        url="https://polyhaven.com/a/drill_press_01", file="drill_press_01_1k.gltf + drill_press_01.bin (textures not downloaded)",
        author="Viktor (Poly Haven)", licence="CC0 1.0", fmt="glTF, Y up, metres"),
}


def preview(m, out, N=420):
    V, F = m.vertices.astype(np.float32), m.faces.astype(np.uint32)
    sc = o3d.t.geometry.RaycastingScene()
    sc.add_triangles(o3d.core.Tensor(V), o3d.core.Tensor(F))
    c = (m.bounds[0] + m.bounds[1]) / 2
    R = np.linalg.norm(m.extents) / 2 * 1.02
    imgs = []
    for d in ([0, 1, 0], [1, 0, 0], [1, 1, -0.7]):
        d = np.asarray(d, float); d /= np.linalg.norm(d)
        r = np.cross(d, [0, 0, 1]); r /= np.linalg.norm(r); u = np.cross(r, d)
        g = np.linspace(-R, R, N)
        X, Y = np.meshgrid(g, -g)
        o = c - d * 3 * R + X[..., None] * r + Y[..., None] * u
        rays = np.concatenate([o, np.broadcast_to(d, o.shape)], -1).reshape(-1, 6).astype(np.float32)
        a = sc.cast_rays(o3d.core.Tensor(rays))
        hit = np.isfinite(a["t_hit"].numpy())
        L = -d + 0.5 * u; L /= np.linalg.norm(L)
        sh = np.abs(a["primitive_normals"].numpy() @ L) * 0.8 + 0.2
        imgs.append((np.where(hit, sh, 1.0).reshape(N, N) * 255).astype(np.uint8))
    o3d.io.write_image(str(out), o3d.geometry.Image(np.ascontiguousarray(np.concatenate(imgs, 1))))


def build(name):
    spec = CASES[name]
    d = ROOT / name
    m, scale, notes = spec["fn"](d)
    m, removed = clean(m)
    m = place(m)
    out = d / "model.stl"
    m.export(str(out), file_type="stl")  # trimesh writes binary STL
    chk = trimesh.load(str(out))
    lab = components(chk)
    with open(out, "rb") as fh:
        head = fh.read(84)
    binary = int.from_bytes(head[80:84], "little") == len(chk.faces)
    st = dict(tris=len(chk.faces), lo=chk.bounds[0], hi=chk.bounds[1], ext=chk.extents,
              watertight=chk.is_watertight, comps=int(lab.max() + 1), binary=binary, scale=scale, removed=removed)
    preview(chk, d / "preview.png")
    src = [f"# {name}", "",
           "Generated by `.local/objects/prepare.py`; edit that script, not this file.", "",
           f"- **What:** {spec['what']}",
           f"- **Source:** {spec['url']}",
           f"- **File:** {spec['file']}",
           f"- **Author:** {spec['author']}",
           f"- **Licence:** {spec['licence']}",
           f"- **Downloaded:** {DOWNLOADED if 'generated' not in spec['url'] else 'n/a (generated ' + DOWNLOADED + ')'}",
           f"- **Original format and units:** {spec['fmt']}",
           f"- **Target size:** {spec['target']}",
           f"- **Scale factor applied:** {scale:.6g} (after any Y-up to Z-up rotation)",
           f"- **Triangles:** {st['tris']:,}",
           f"- **Bounds (m):** x {st['lo'][0]:.3f} .. {st['hi'][0]:.3f}, y {st['lo'][1]:.3f} .. {st['hi'][1]:.3f}, z {st['lo'][2]:.3f} .. {st['hi'][2]:.3f}",
           f"- **Extents (m):** {st['ext'][0]:.3f} x {st['ext'][1]:.3f} x {st['ext'][2]:.3f}",
           f"- **Watertight:** {'yes' if st['watertight'] else 'no'}; connected components: {st['comps']}",
           f"- **Binary STL:** {'yes' if binary else 'NO'}",
           f"- **Repairs:** merged duplicate vertices; removed {removed} degenerate or duplicate faces." , ""]
    src += ["## Notes", ""] + [f"- {n}" for n in notes] + ["", "Preview: `preview.png` (front, side, iso; orthographic)."]
    (d / "SOURCE.md").write_text("\n".join(src) + "\n")
    print(f"{name}: {st['tris']:,} tris, ext {np.round(st['ext'], 3).tolist()}, watertight {st['watertight']}, comps {st['comps']}, binary {binary}")
    return st


if __name__ == "__main__":
    for name in sys.argv[1:] or ["concave-machine"]:
        build(name)
