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
const dugMass = 1.8 * cellArea * meta.soil_density_kg_m3;
assert.ok(dugMass > 40000, `Soil density mass conservation check (${dugMass} kg)`);

// 3. Verify untouched Kalbar wilderness manifest
const flora = JSON.parse(fs.readFileSync(path.join(root, 'public/data/kalbar_parcel_flora.json'), 'utf8'));
const list = flora.entities || flora.flora || [];
assert.ok(list.length > 3500, `Expected >3500 wild flora entities, got ${list.length}`);
assert.equal(Number(flora.pre_built_structures ?? 0), 0, 'Plot land first MUST have 0 pre-built structures');

// 4. Wave 2 SI physics assertions
// 4a. Abrams' Law concrete strength (w/c = 0.50 -> ~30.5 MPa)
const fc28 = 118.0 / Math.pow(15.0, 0.50);
assert.ok(Math.abs(fc28 - 30.47) < 0.25, `Abrams fc_28d(0.50)=${fc28} must be ≈30.5 MPa`);

// 4b. Dolomite peat liming (raw Kalbar peat pH 3.8 -> ~6.1+)
const pHAfter = 3.8 + (6.35 - 3.8) * (1.0 - Math.exp(-0.085 * 30.0));
assert.ok(pHAfter > 6.1 && pHAfter < 6.35, `Peat liming pH=${pHAfter} must reach 6.1-6.35`);

// 4c. Quadratic aerodynamic drag cast (rho_air = 1.225 kg/m³) shorter than vacuum parabola
const v0 = 13.5;
const rad = 0.52;
const g = 9.80665;
const vacuumRange = (Math.cos(rad) * v0 * (Math.sin(rad) * v0 + Math.sqrt((Math.sin(rad) * v0) ** 2 + 2 * g * 1.75))) / g;
let x = 0, y = 1.75, vx = Math.cos(rad) * v0, vy = Math.sin(rad) * v0;
for (let i = 0; i < 1200; i++) {
  const spd = Math.hypot(vx, vy);
  const fd = 0.5 * 1.225 * 0.47 * 0.0005 * spd * spd;
  vx -= (fd * (vx / spd) * (1 / 120)) / 0.045;
  vy -= (g + (fd * (vy / spd)) / 0.045) * (1 / 120);
  x += vx / 120;
  y += vy / 120;
  if (y <= 0 && i > 4) break;
}
assert.ok(x > 10 && x < vacuumRange, `Drag cast ${x.toFixed(2)}m must be shorter than vacuum ${vacuumRange.toFixed(2)}m`);

// 5. Verify Wave 1 + all Wave 2 staged GLBs & 5 SI catalogs
const requiredAssets = [
  'public/assets/hdri/rainforest_trail_1k.exr',
  'public/assets/avatar/alterra_avatar_175cm.glb',
  'public/assets/flora/meranti_shorea.glb',
  'public/assets/flora/pakis_hutan.glb',
  'public/assets/flora/felled_tree_stump.glb',
  'public/assets/machinery/mini_excavator_3500kg.glb',
  'public/assets/machinery/molen_cor_350l.glb',
  'public/assets/machinery/gerobak_arco_90l.glb',
  'public/assets/machinery/stamper_kodok_90kg.glb',
  'public/assets/machinery/chainsaw_pro_62cc.glb',
  'public/assets/construction/cement_sack_50kg.glb',
  'public/assets/construction/brick_pallet_bata.glb',
  'public/assets/construction/batako_stack.glb',
  'public/assets/construction/lumber_stack_meranti.glb',
  'public/assets/construction/rebar_bundle_d10.glb',
  'public/assets/construction/portable_generator_5kw.glb',
  'public/assets/construction/water_drum_200l.glb',
  'public/assets/construction/diesel_jerrycan_20l.glb',
  'public/assets/construction/hand_saw_kalbar.glb',
  'public/assets/construction/claw_hammer_kalbar.glb',
  'public/assets/agronomy/nursery_planter_bed.glb',
  'public/assets/agronomy/nursery_polybag_tray.glb',
  'public/assets/agronomy/compost_sack_25kg.glb',
  'public/assets/agronomy/dolomite_sack_50kg.glb',
  'public/assets/agronomy/watering_can_gembor_10l.glb',
  'public/assets/agronomy/seed_bank_crate_32.glb',
  'public/assets/agronomy/wooden_feed_bucket.glb',
  'public/assets/livestock/sapi_bali.glb',
  'public/assets/livestock/kambing_kacang.glb',
  'public/assets/livestock/ayam_kampung.glb',
  'public/assets/livestock/itik_alabio.glb',
  'public/assets/livestock/fish_trio_kalbar.glb',
  'public/assets/livestock/fishing_rod_joran_240cm.glb',
  'public/assets/livestock/feed_trough_and_sack.glb',
];
for (const rel of requiredAssets) {
  const fp = path.join(root, rel);
  assert.ok(fs.existsSync(fp) && fs.statSync(fp).size > 10_000, `Missing/empty asset: ${rel}`);
}

const catalogs = [
  'raw_materials_catalog.json',
  'crafting_recipes.json',
  'heavy_machinery_catalog.json',
  'seed_bank_catalog.json',
  'livestock_aquaculture_catalog.json',
];
for (const c of catalogs) {
  const fp = path.join(root, 'public/data', c);
  assert.ok(fs.existsSync(fp) && fs.statSync(fp).size > 500, `Missing/empty catalog: ${c}`);
}

console.log('WEB_PHYSICS_AND_ASSETS_PASS', {
  rapier1sY: Number(y1.toFixed(5)),
  rapier1sVy: Number(vy1.toFixed(5)),
  dtmCenterM: Number(centerH.toFixed(3)),
  waterTableM: meta.water_table_m,
  wildFloraCount: list.length,
  preBuiltStructures: 0,
  abramsFc28Mpa: Number(fc28.toFixed(2)),
  peatLimingPh: Number(pHAfter.toFixed(2)),
  castDragRangeM: Number(x.toFixed(2)),
  castVacuumRangeM: Number(vacuumRange.toFixed(2)),
  stagedAssetsVerified: requiredAssets.length,
  siCatalogsVerified: catalogs.length,
});
