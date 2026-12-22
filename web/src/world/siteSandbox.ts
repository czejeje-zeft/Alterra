import { Group } from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { DiggableTerrain } from './diggableTerrain';
import type { KalbarFloraManager } from './kalbarFlora';
import type { SiPhysicsWorld } from '../physics/siPhysics';

interface PropSpec {
  url: string;
  ox: number;
  oz: number;
  yaw: number;
  scale?: number;
  collider?: [number, number, number];
  kind?: 'excavator' | 'molen' | 'arco' | 'stamper' | 'chainsaw' | 'material';
}

const SITE_LAYOUT: PropSpec[] = [
  // Hero heavy machinery lineup on compacted clearing pad
  { url: '/assets/machinery/mini_excavator_3500kg.glb', ox: -3.2, oz: -1.8, yaw: 0.48, collider: [1.9, 1.3, 0.85], kind: 'excavator' },
  { url: '/assets/machinery/molen_cor_350l.glb', ox: 1.6, oz: -1.4, yaw: -0.55, collider: [0.75, 0.72, 0.55], kind: 'molen' },
  { url: '/assets/machinery/gerobak_arco_90l.glb', ox: 3.4, oz: 0.8, yaw: -2.2, collider: [0.75, 0.35, 0.35], kind: 'arco' },
  { url: '/assets/machinery/stamper_kodok_90kg.glb', ox: 0.2, oz: 1.5, yaw: 0.85, collider: [0.52, 0.45, 0.25], kind: 'stamper' },
  { url: '/assets/machinery/chainsaw_pro_62cc.glb', ox: -1.0, oz: 2.2, yaw: 0.35, kind: 'chainsaw' },
  // Raw construction materials & site utilities (100% real CC0 Poly Haven scans + 2K re-skinned masonry/timber)
  { url: '/assets/construction/cement_sack_50kg.glb', ox: 2.2, oz: -3.4, yaw: 0.22, collider: [0.4, 0.22, 0.32], kind: 'material' },
  { url: '/assets/construction/cement_sack_50kg.glb', ox: 2.75, oz: -3.25, yaw: -0.18, kind: 'material' },
  { url: '/assets/construction/cement_sack_50kg.glb', ox: 2.45, oz: -3.28, yaw: 1.45, scale: 1.0, kind: 'material' },
  { url: '/assets/construction/brick_pallet_bata.glb', ox: -0.9, oz: -3.2, yaw: 0.15, collider: [0.45, 0.24, 0.34], kind: 'material' },
  { url: '/assets/construction/batako_stack.glb', ox: 0.4, oz: -3.4, yaw: 0.08, collider: [0.44, 0.22, 0.22], kind: 'material' },
  { url: '/assets/construction/lumber_stack_meranti.glb', ox: -4.6, oz: 2.1, yaw: 0.3, collider: [1.2, 0.24, 0.55], kind: 'material' },
  { url: '/assets/construction/rebar_bundle_d10.glb', ox: -3.8, oz: 3.4, yaw: 0.32, kind: 'material' },
  { url: '/assets/construction/portable_generator_5kw.glb', ox: 4.8, oz: -1.6, yaw: -0.55, collider: [0.42, 0.36, 0.3], kind: 'material' },
  { url: '/assets/construction/water_drum_200l.glb', ox: 3.4, oz: -1.0, yaw: 0.4, collider: [0.32, 0.45, 0.32], kind: 'material' },
  { url: '/assets/construction/diesel_jerrycan_20l.glb', ox: 4.15, oz: -0.65, yaw: 0.65, kind: 'material' },
  { url: '/assets/construction/hand_saw_kalbar.glb', ox: -4.1, oz: 1.45, yaw: 0.9, kind: 'material' },
  { url: '/assets/construction/claw_hammer_kalbar.glb', ox: -3.65, oz: 1.55, yaw: -0.5, kind: 'material' },
];

export class SiteConstructionSandbox {
  deployed = false;
  anchorX = -13.5;
  anchorZ = -10.5;
  dieselLiters = 20.0;
  totalConcreteKg = 0;
  lastFc28Mpa = 30.5;
  group: any = new Group();
  private molenObj: any = null;
  private excObj: any = null;
  private animT = 0;
  private colliders: any[] = [];
  private glbCache = new Map<string, any>();

  /** Abrams' Law calibrated to SNI Portland cement (w/c = 0.50 -> ~30.5 MPa 28-day strength). */
  static abramsConcreteMpa(wcRatio: number): number {
    const clamped = Math.max(0.32, Math.min(0.85, wcRatio));
    return 118.0 / Math.pow(15.0, clamped);
  }

  private async loadModel(loader: GLTFLoader, url: string): Promise<any> {
    if (!this.glbCache.has(url)) {
      const gltf = await loader.loadAsync(url);
      this.glbCache.set(url, gltf.scene);
    }
    return this.glbCache.get(url).clone(true);
  }

  async deploySite(
    cx: number,
    cz: number,
    scene: any,
    terrain: DiggableTerrain,
    flora: KalbarFloraManager,
    physics: SiPhysicsWorld
  ): Promise<void> {
    if (this.deployed) return;
    this.anchorX = cx;
    this.anchorZ = cz;
    this.group.name = 'AlterraConstructionSite';
    scene.add(this.group);

    // Clear wild Kalbar vegetation inside the compacted worksite pad (player clears ground!)
    for (let i = 0; i < 6; i++) {
      flora.sinkAroundParit(cx, cz, 8.8);
    }

    // Subtle leveling on site center by excavating a shallow pad (~0.12 m) if bumpy
    terrain.excavate(cx, cz, 7.0, 0.08);
    physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);

    const loader = new GLTFLoader();
    let cementIdx = 0;
    for (const spec of SITE_LAYOUT) {
      let obj: any;
      try {
        obj = await this.loadModel(loader, spec.url);
      } catch (err) {
        console.warn('Site GLB load failed:', spec.url, err);
        continue;
      }
      obj.traverse((o: any) => {
        if (o.isMesh) {
          o.castShadow = true;
          o.receiveShadow = true;
        }
      });
      const wx = cx + spec.ox;
      const wz = cz + spec.oz;
      let wy = terrain.sampleHeight(wx, wz);
      // Stack 3rd cement sack cleanly on top of the first two
      if (spec.url.includes('cement_sack_50kg')) {
        cementIdx += 1;
        if (cementIdx === 3) wy += 0.145;
      }
      obj.position.set(wx, wy, wz);
      obj.rotation.y = spec.yaw;
      if (spec.scale) obj.scale.setScalar(spec.scale);
      this.group.add(obj);

      if (spec.kind === 'molen') this.molenObj = obj;
      if (spec.kind === 'excavator') this.excObj = obj;

      if (spec.collider) {
        const [hx, hy, hz] = spec.collider;
        this.colliders.push(physics.addStaticBoxCollider(wx, wy, wz, hx, hy, hz));
      }
    }
    this.deployed = true;
  }

  operateAction(
    px: number,
    pz: number,
    facingYaw: number,
    terrain: DiggableTerrain,
    physics: SiPhysicsWorld
  ): { concreteAddedKg: number; fc28Mpa: number; dieselL: number } {
    // 240 L max molen batch × 2400 kg/m³ = 576 kg fresh wet concrete, w/c = 0.50
    const batchKg = 576.0;
    this.totalConcreteKg += batchKg;
    this.lastFc28Mpa = SiteConstructionSandbox.abramsConcreteMpa(0.5);
    this.dieselLiters = Math.max(0, this.dieselLiters - 0.65);

    const fx = px + Math.sin(facingYaw) * 3.4;
    const fz = pz + Math.cos(facingYaw) * 3.4;
    terrain.excavate(fx, fz, 4.6, 0.85);
    physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);
    return { concreteAddedKg: batchKg, fc28Mpa: this.lastFc28Mpa, dieselL: this.dieselLiters };
  }

  update(dt: number): void {
    if (!this.deployed) return;
    this.animT += dt;
    // Rotate concrete mixer drum subtly (24 rpm idle demonstration)
    if (this.molenObj) {
      this.molenObj.rotation.z = Math.sin(this.animT * 2.513) * 0.018;
      this.molenObj.position.y += Math.sin(this.animT * 28.0) * 0.00025;
    }
    // Subtle diesel engine idle vibration on mini excavator cab
    if (this.excObj) {
      this.excObj.rotation.z = Math.sin(this.animT * 19.0) * 0.002;
    }
  }
}
