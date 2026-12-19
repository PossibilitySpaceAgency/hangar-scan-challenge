// Instanced-cube cell layers (coverage, envelope). Display projection of server arrays.
import * as THREE from 'three';

export function cellMesh(grid, indices, colors, opacity, scale) {
  const [, ny, nz] = grid.shape, p = grid.pitch_m, o = grid.origin_m;
  const geo = new THREE.BoxGeometry(p * scale, p * scale, p * scale);
  const mat = new THREE.MeshBasicMaterial({ transparent: opacity < 1, opacity, depthWrite: opacity >= 0.95 });
  const mesh = new THREE.InstancedMesh(geo, mat, indices.length);
  const m = new THREE.Matrix4(), c = new THREE.Color();
  for (let n = 0; n < indices.length; n++) {
    const f = indices[n], k = f % nz, j = Math.floor(f / nz) % ny, i = Math.floor(f / (nz * ny));
    m.makeTranslation(o[0] + p * i, o[1] + p * j, o[2] + p * k);
    mesh.setMatrixAt(n, m);
    c.setRGB(colors[3 * n], colors[3 * n + 1], colors[3 * n + 2]);
    mesh.setColorAt(n, c);
  }
  mesh.instanceMatrix.needsUpdate = true;
  if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  mesh.userData.cells = indices;
  mesh.frustumCulled = false;
  return mesh;
}

// centre of flat cell f in metres
export function cellCentre(grid, f) {
  const [, ny, nz] = grid.shape, p = grid.pitch_m, o = grid.origin_m;
  const k = f % nz, j = Math.floor(f / nz) % ny, i = Math.floor(f / (nz * ny));
  return [o[0] + p * i, o[1] + p * j, o[2] + p * k];
}
