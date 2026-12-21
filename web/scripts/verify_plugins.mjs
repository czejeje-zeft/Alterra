import * as THREE from 'three';
import RAPIER from '@dimforge/rapier3d-compat';
import { TilesRenderer } from '3d-tiles-renderer';
import { computeBoundsTree, disposeBoundsTree, acceleratedRaycast } from 'three-mesh-bvh';
import * as SunCalc from 'suncalc';

// Attach BVH acceleration for fast raycasting on real-world terrain & 3D tiles
THREE.BufferGeometry.prototype.computeBoundsTree = computeBoundsTree;
THREE.BufferGeometry.prototype.disposeBoundsTree = disposeBoundsTree;
THREE.Mesh.prototype.raycast = acceleratedRaycast;

// Test real solar ephemeris for Indonesia starter anchor (2026-06-21 12:00 WIB)
const sunPos = SunCalc.getPosition(new Date('2026-06-21T05:00:00Z'), -6.2088, 106.8456);
if (!Number.isFinite(sunPos.altitude) || !Number.isFinite(sunPos.azimuth)) {
  throw new Error('SunCalc returned invalid solar angles');
}

// Verify 3d-tiles-renderer class availability
if (typeof TilesRenderer !== 'function') {
  throw new Error('TilesRenderer not loaded');
}

// Verify Rapier3D real-gravity kinematics (120 Hz, g = -9.80665 m/s²)
await RAPIER.init();
const world = new RAPIER.World({ x: 0, y: -9.80665, z: 0 });
world.timestep = 1 / 120;
const body = world.createRigidBody(
  RAPIER.RigidBodyDesc.dynamic().setTranslation(0, 4.903325, 0).setLinearDamping(0)
);
world.createCollider(RAPIER.ColliderDesc.ball(0.5).setDensity(7850), body);
for (let i = 0; i < 120; i++) world.step();
const y = body.translation().y;
const vy = body.linvel().y;
if (Math.abs(y) > 0.15 || Math.abs(vy + 9.80665) > 0.25) {
  throw new Error(`Rapier3D free-fall check failed: y=${y}, vy=${vy}`);
}

const sunAltDeg = Number(sunPos.altitude.toFixed(2));
if (sunAltDeg < 0 || sunAltDeg > 90) {
  throw new Error(`Unexpected midday solar altitude: ${sunAltDeg} deg`);
}

console.log('WEB_PLUGINS_PASS', {
  tilesRenderer: typeof TilesRenderer,
  bvh: typeof computeBoundsTree,
  sunAltitudeDeg: sunAltDeg,
  rapier1sY: Number(y.toFixed(5)),
  rapier1sVy: Number(vy.toFixed(5)),
});
