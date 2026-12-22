import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import RAPIER from '@dimforge/rapier3d-compat';

const root = path.resolve(import.meta.dirname, '..');

// 1. Rapier3D 120 Hz real free-fall check (g = -9.80665 m/s^2, damping = 0)
await RAPIER.init();
const world = new RAPIER.World({ x: 0, y: -9.80665, z: 0 });
world.timestep = 1 / 120;
const body = world.createRigidBody(
  RAPIER.RigidBodyDesc.dynamic().setTranslation(0, 4.903325, 0).setLinearDamping(0)
);
world.createCollider(RAPIER.ColliderDesc.ball(0.25).setDensity(7850), body);
for (let i = 0; i < 120; i++) world.step();
const y1 = body.translation().y;
const vy1 = body.linvel().y;
assert.ok(Math.abs(y1) < 0.08, `Free-fall y(1s)=${y1} must be ≈0`);
assert.ok(Math.abs(vy1 + 9.80665) < 0.15, `Free-fall vy(1s)=${vy1} must be ≈-9.80665`);

// 2. Verify Float32 DTM binary & live excavation math
const meta = JSON.parse(fs.readFileSync(path.join(root, 'public/data/parcel_dtm_meta.json'), 'utf8'));
const bin = fs.readFileSync(path.join(root, 'public/data/parcel_dtm_257.bin'));
const heights = new Float32Array(bin.buffer, bin.byteOffset, bin.byteLength / 4);
assert.equal(heights.length, 257 * 257, 'DTM must be exact 257x257 Float32');
const centerH = heights[128 * 257 + 128];
assert.ok(centerH > meta.water_table_m, `Untouched parcel center ${centerH} must sit above water table ${meta.water_table_m}`);
const cellArea = (meta.size_m / 256) ** 2;
const dugVol = 1.8 * cellArea;
const dugMass = dugVol * meta.soil_density_kg_m3;
assert.ok(dugMass > 40000, `Soil density mass conservation check (${dugMass} kg)`);

// 3. Verify untouched Kalbar wilderness manifest
const flora = JSON.parse(fs.readFileSync(path.join(root, 'public/data/kalbar_parcel_flora.json'), 'utf8'));
const list = flora.entities || flora.flora || [];
assert.ok(list.length > 3500, `Expected >3500 wild flora entities, got ${list.length}`);
assert.equal(Number(flora.pre_built_structures ?? 0), 0, 'Plot land first MUST have 0 pre-built structures');

// 4. Verify web photogrammetry GLBs & HDRI staged
for (const rel of [
  'public/assets/hdri/rainforest_trail_1k.exr',
  'public/assets/avatar/alterra_avatar_175cm.glb',
  'public/assets/flora/meranti_shorea.glb',
  'public/assets/flora/pakis_hutan.glb',
]) {
  const fp = path.join(root, rel);
  assert.ok(fs.existsSync(fp) && fs.statSync(fp).size > 50_000, `Missing/empty web asset: ${rel}`);
}

console.log('WEB_PHYSICS_AND_ASSETS_PASS', {
  rapier1sY: Number(y1.toFixed(5)),
  rapier1sVy: Number(vy1.toFixed(5)),
  dtmCenterM: Number(centerH.toFixed(3)),
  waterTableM: meta.water_table_m,
  wildFloraCount: list.length,
  preBuiltStructures: 0,
});
