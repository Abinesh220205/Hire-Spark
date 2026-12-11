// Copies the MediaPipe Face Mesh runtime (wasm + model) into public/ so eye tracking works offline / without a CDN.
import { cpSync, existsSync, mkdirSync } from "node:fs";
const src = "node_modules/@mediapipe/face_mesh", dst = "public/mediapipe/face_mesh";
if (!existsSync(src)) { console.warn("face_mesh not installed; skipping"); process.exit(0); }
mkdirSync(dst, { recursive: true });
for (const f of ["face_mesh.js", "face_mesh.binarypb", "face_mesh_solution_packed_assets.data", "face_mesh_solution_packed_assets_loader.js",
  "face_mesh_solution_simd_wasm_bin.js", "face_mesh_solution_simd_wasm_bin.wasm", "face_mesh_solution_simd_wasm_bin.data",
  "face_mesh_solution_wasm_bin.js", "face_mesh_solution_wasm_bin.wasm"]) cpSync(`${src}/${f}`, `${dst}/${f}`);
console.log("MediaPipe assets copied");
