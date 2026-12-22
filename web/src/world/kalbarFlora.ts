import { DoubleSide, InstancedMesh, Matrix4, Quaternion, Vector3 } from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { DiggableTerrain } from './diggableTerrain';
import type { SiPhysicsWorld } from '../physics/siPhysics';

interface FloraEntity {
  id: string;
  species: string;
  x: number;
  z: number;
  yaw: number;
  scale: number;
  solid: boolean;
  massKg: number;
  active: boolean;
  instIndex: number;
  colliderBody: any;
}

interface SpeciesGroup {
  meshes: { inst: any; localMat: any }[];
  entities: FloraEntity[];
}

const SOLID_SPECIES = new Set(['meranti_shorea', 'pulai_ramin', 'nibung_palm', 'mahang_pioneer', 'fallen_meranti_log']);

const MAX_PER_SPECIES_GPU: Record<string, number> = {
  meranti_shorea: 35,
  pulai_ramin: 30,
  nibung_palm: 22,
  mahang_pioneer: 42,
  fallen_meranti_log: 16,
  pakis_hutan: 140,
  karamunting_semak: 75,
  rumput_rawa_semak: 160,
};

// Software (NO_GPU) caps keep lush multi-layer rainforest framing around [0,0], [0,14], [8,-26]
const MAX_PER_SPECIES_SW: Record<string, number> = {
  meranti_shorea: 8,
  pulai_ramin: 7,
  nibung_palm: 6,
  mahang_pioneer: 9,
  fallen_meranti_log: 5,
  pakis_hutan: 28,
  karamunting_semak: 6,
  rumput_rawa_semak: 26,
};

const FOCAL_POINTS: [number, number][] = [
  [0, 0],     // Explorer spawn
  [0, 14],    // Eye-Level Hutan sightline
  [8, -26],   // Demo Parit Galian banks
];

function getPosXZ(raw: any): [number, number] {
  const arr = raw.pos_godot_m ?? raw.pos_m;
  return [Number(arr?.[0] ?? raw.x ?? 0), Number(arr?.[2] ?? raw.z ?? 0)];
}

function minFocalDistSq(x: number, z: number): number {
  let best = Infinity;
  for (const [fx, fz] of FOCAL_POINTS) {
    const d = (x - fx) * (x - fx) + (z - fz) * (z - fz);
    if (d < best) best = d;
  }
  return best;
}

export class KalbarFloraManager {
  entities: FloraEntity[] = [];
  totalManifestCount = 0;
  preBuiltStructures = 0;
  totalTimberKg = 0;
  private groups = new Map<string, SpeciesGroup>();
  private physics: SiPhysicsWorld | null = null;
  private terrain: DiggableTerrain | null = null;

  async load(
    scene: any,
    terrain: DiggableTerrain,
    physics: SiPhysicsWorld,
    onProgress?: (msg: string, pct: number) => void,
    isSoftwareRenderer = false
  ): Promise<void> {
    this.terrain = terrain;
    this.physics = physics;
    const caps = isSoftwareRenderer ? MAX_PER_SPECIES_SW : MAX_PER_SPECIES_GPU;

    const manifestRes = await fetch('/data/kalbar_parcel_flora.json');
    const manifest = await manifestRes.json();
    const rawList: any[] = manifest.entities || manifest.flora || [];
    this.totalManifestCount = rawList.length;
    this.preBuiltStructures = Number(manifest.pre_built_structures ?? 0);

    // Group entities sorted closest to any of our 3 hero sightlines
    const bySpecies = new Map<string, any[]>();
    for (const e of rawList) {
      const sp = String(e.species || '');
      if (!sp) continue;
      if (!bySpecies.has(sp)) bySpecies.set(sp, []);
      bySpecies.get(sp)!.push(e);
    }

    const loader = new GLTFLoader();
    const speciesKeys = Array.from(bySpecies.keys());
    const tmpPos = new Vector3();
    const tmpQuat = new Quaternion();
    const tmpScale = new Vector3();
    const tmpUp = new Vector3(0, 1, 0);
    const tmpMat = new Matrix4();
    const finalMat = new Matrix4();

    let done = 0;
    for (const sp of speciesKeys) {
      onProgress?.(`Loading real photogrammetry: ${sp.replace(/_/g, ' ')}…`, 35 + Math.round((done / speciesKeys.length) * 40));
      done++;
      const list = bySpecies.get(sp) || [];
      list.sort((a, b) => {
        const [ax, az] = getPosXZ(a);
        const [bx, bz] = getPosXZ(b);
        return minFocalDistSq(ax, az) - minFocalDistSq(bx, bz);
      });
      const maxCap = caps[sp] ?? 12;
      const chosen = list.slice(0, maxCap);
      if (chosen.length === 0) continue;

      let gltf: any;
      try {
        gltf = await loader.loadAsync(`/assets/flora/${sp}.glb`);
      } catch (err) {
        console.warn(`Flora GLB missing: ${sp}`, err);
        continue;
      }

      gltf.scene.updateMatrixWorld(true);
      const childMeshes: { geo: any; mat: any; localMat: any }[] = [];
      gltf.scene.traverse((node: any) => {
        if (node.isMesh && node.geometry) {
          const mat = node.material?.clone ? node.material.clone() : node.material;
          if (mat) {
            const mname = String(mat.name || '').toLowerCase();
            const isLeaf = mname.includes('leaf') || mname.includes('leaves') || mname.includes('fern') || mname.includes('foliage') || mname.includes('grass') || mname.includes('petal') || mname.includes('anthurium') || mname.includes('calathea');
            const isTrunk = mname.includes('trunk') || mname.includes('bark') || mname.includes('log') || mname.includes('branch');
            // Only apply cutout double-sided alpha to actual foliage cards (never solid trunks!)
            if (isLeaf || mat.alphaMap || mat.transparent) {
              mat.side = DoubleSide;
              mat.alphaTest = 0.32;
              mat.transparent = false;
              mat.depthWrite = true;
              if (mat.color) mat.color.multiplyScalar(0.88);
            } else if (isTrunk && mat.color) {
              // Warm natural Borneo hardwood bark slightly so sky IBL never tints trunks cold blue
              mat.color.setRGB(
                Math.min(1, mat.color.r * 0.92 + 0.04),
                Math.min(1, mat.color.g * 0.88 + 0.02),
                Math.min(1, mat.color.b * 0.72)
              );
            }
            // Strip expensive multi-lobe physical extensions so software WebGL2 renders crisp & fast
            if (mat.isMeshPhysicalMaterial) {
              mat.clearcoat = 0;
              mat.sheen = 0;
              mat.transmission = 0;
              mat.ior = 1.5;
            }
          }
          childMeshes.push({
            geo: node.geometry,
            mat,
            localMat: node.matrixWorld.clone(),
          });
        }
      });

      const grpMeshes = childMeshes.map((cm) => {
        const inst = new InstancedMesh(cm.geo, cm.mat, chosen.length);
        inst.castShadow = SOLID_SPECIES.has(sp);
        inst.receiveShadow = true;
        inst.frustumCulled = false;
        scene.add(inst);
        return { inst, localMat: cm.localMat };
      });

      const groupEntities: FloraEntity[] = [];
      for (let i = 0; i < chosen.length; i++) {
        const raw = chosen[i];
        const [wx, wz] = getPosXZ(raw);
        let px = wx;
        let pz = wz;
        // Keep natural clearing around avatar spawn (0, 0), Explorer camera (1.1, 3.8), and Forest camera (-2.2, 4.2)
        if (SOLID_SPECIES.has(sp)) {
          if (Math.hypot(px, pz) < 5.5) {
            const ang = Math.atan2(pz || 0.4, px || -0.7);
            px = Math.cos(ang) * 6.8;
            pz = Math.sin(ang) * 6.8;
          }
          if (Math.hypot(px - 1.1, pz - 3.8) < 3.4) px += px >= 1.1 ? 3.8 : -3.8;
          if (Math.hypot(px + 2.2, pz - 4.2) < 3.8) px += px >= -2.2 ? 4.2 : -4.2;
        }
        const yaw = Number(raw.yaw_rad ?? raw.rotation_y ?? Math.random() * Math.PI * 2);
        const sc = Number(raw.scale ?? 1.0) * (sp === 'meranti_shorea' || sp === 'pulai_ramin' ? 0.92 : sp === 'pakis_hutan' ? 1.55 : sp === 'rumput_rawa_semak' ? 1.45 : 1.0);
        // Sink buttress trunks & fallen logs organically into soft peat floor (no white skirts or floating ends)
        const sink = sp === 'fallen_meranti_log' ? 0.36 : (SOLID_SPECIES.has(sp) ? 0.32 : 0.05);
        const gy = terrain.sampleHeight(px, pz) - sink;

        tmpPos.set(px, gy, pz);
        tmpQuat.setFromAxisAngle(tmpUp, yaw);
        tmpScale.set(sc, sc, sc);
        tmpMat.compose(tmpPos, tmpQuat, tmpScale);

        for (const gm of grpMeshes) {
          finalMat.multiplyMatrices(tmpMat, gm.localMat);
          gm.inst.setMatrixAt(i, finalMat);
        }

        const solid = SOLID_SPECIES.has(sp);
        let colliderBody: any = null;
        if (solid && sp !== 'fallen_meranti_log') {
          const rad = Number(raw.trunk_radius_m ?? (sp === 'meranti_shorea' ? 0.38 : sp === 'pulai_ramin' ? 0.34 : 0.22));
          colliderBody = physics.addSolidTrunkCollider(px, gy, pz, rad, 6.0);
        }

        const ent: FloraEntity = {
          id: String(raw.id || `${sp}_${i}`),
          species: sp,
          x: px,
          z: pz,
          yaw,
          scale: sc,
          solid,
          massKg: Number(raw.estimated_mass_kg ?? raw.mass_kg ?? (solid ? 380.0 : 8.5)),
          active: true,
          instIndex: i,
          colliderBody,
        };
        groupEntities.push(ent);
        this.entities.push(ent);
      }

      for (const gm of grpMeshes) {
        gm.inst.instanceMatrix.needsUpdate = true;
      }
      this.groups.set(sp, { meshes: grpMeshes, entities: groupEntities });
    }
  }

  clearNearest(wx: number, wz: number, radiusM = 4.2): FloraEntity | null {
    let best: FloraEntity | null = null;
    let bestD = radiusM;
    for (const e of this.entities) {
      if (!e.active) continue;
      const d = Math.hypot(e.x - wx, e.z - wz);
      if (d < bestD) {
        bestD = d;
        best = e;
      }
    }
    if (!best) return null;
    best.active = false;
    this.totalTimberKg += best.massKg;
    if (best.colliderBody && this.physics) {
      this.physics.removeRigidBody(best.colliderBody);
      best.colliderBody = null;
    }
    const grp = this.groups.get(best.species);
    if (grp) {
      const hidden = new Matrix4().makeScale(0, 0, 0);
      for (const gm of grp.meshes) {
        gm.inst.setMatrixAt(best.instIndex, hidden);
        gm.inst.instanceMatrix.needsUpdate = true;
      }
    }
    return best;
  }

  sinkAroundParit(cx: number, cz: number, radiusM: number): void {
    if (!this.terrain) return;
    const hidden = new Matrix4().makeScale(0, 0, 0);
    for (const e of this.entities) {
      if (!e.active) continue;
      if (Math.hypot(e.x - cx, e.z - cz) < radiusM) {
        e.active = false;
        if (e.colliderBody && this.physics) {
          this.physics.removeRigidBody(e.colliderBody);
          e.colliderBody = null;
        }
        const grp = this.groups.get(e.species);
        if (grp) {
          for (const gm of grp.meshes) {
            gm.inst.setMatrixAt(e.instIndex, hidden);
            gm.inst.instanceMatrix.needsUpdate = true;
          }
        }
      }
    }
  }
}
