import {
  BufferGeometry,
  Group,
  Line,
  LineBasicMaterial,
  Mesh,
  MeshStandardMaterial,
  SphereGeometry,
  Vector3,
} from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { DiggableTerrain } from './diggableTerrain';
import type { KalbarFloraManager } from './kalbarFlora';
import { GRAVITY, RHO_AIR, type SiPhysicsWorld } from '../physics/siPhysics';

interface LivestockAgent {
  obj: any;
  homeX: number;
  homeZ: number;
  x: number;
  z: number;
  targetX: number;
  targetZ: number;
  speedMs: number;
  wanderRadius: number;
  phase: number;
  waitTimer: number;
  swims?: boolean;
}

interface FishSwimmer {
  obj: any;
  cx: number;
  cz: number;
  rx: number;
  rz: number;
  angle: number;
  speed: number;
  depthY: number;
}

export class FarmAndAquacultureSandbox {
  farmDeployed = false;
  paritStocked = false;
  soilPh = 3.8; // Raw Kalimantan Barat peat baseline (acidic!)
  totalFishCaught = 0;
  lastCastRangeM = 0;

  group: any = new Group();
  aquaGroup: any = new Group();
  private livestock: LivestockAgent[] = [];
  private fish: FishSwimmer[] = [];
  private bobber: any = null;
  private castLine: any = null;
  private castState: 'idle' | 'airborne' | 'floating' = 'idle';
  private castPos = new Vector3();
  private castVel = new Vector3();
  private castOrigin = new Vector3();
  private castFloatTimer = 0;
  private glbCache = new Map<string, any>();

  /** Asymptotic dolomite liming curve matching AlterraSoilChemistry (peat pH 3.8 -> ~6.2 max). */
  static applyDolomitePh(currentPh: number, kgApplied: number): number {
    const pMax = 6.35;
    const k = 0.085;
    return currentPh + (pMax - currentPh) * (1.0 - Math.exp(-k * Math.max(0, kgApplied)));
  }

  /** Ballistic quadratic-drag cast integrator (120 Hz fixed step, rho_air = 1.225 kg/m³). */
  static simulateCastRangeM(v0: number, angleDeg: number, massKg = 0.045, cd = 0.47, areaM2 = 0.0005): number {
    const dt = 1 / 120;
    const rad = (angleDeg * Math.PI) / 180;
    let x = 0;
    let y = 1.75;
    let vx = Math.cos(rad) * v0;
    let vy = Math.sin(rad) * v0;
    for (let i = 0; i < 1200; i++) {
      const spd = Math.hypot(vx, vy);
      const fd = 0.5 * RHO_AIR * cd * areaM2 * spd * spd;
      const ax = spd > 1e-4 ? -(fd * (vx / spd)) / massKg : 0;
      const ay = -GRAVITY + (spd > 1e-4 ? -(fd * (vy / spd)) / massKg : 0);
      vx += ax * dt;
      vy += ay * dt;
      x += vx * dt;
      y += vy * dt;
      if (y <= 0 && i > 4) break;
    }
    return x;
  }

  private async loadModel(loader: GLTFLoader, url: string): Promise<any> {
    if (!this.glbCache.has(url)) {
      const gltf = await loader.loadAsync(url);
      this.glbCache.set(url, gltf.scene);
    }
    return this.glbCache.get(url).clone(true);
  }

  async deployFarm(
    cx: number,
    cz: number,
    scene: any,
    terrain: DiggableTerrain,
    flora: KalbarFloraManager,
    physics: SiPhysicsWorld
  ): Promise<void> {
    if (this.farmDeployed) return;
    this.group.name = 'AlterraFarmAndLivestock';
    scene.add(this.group);

    // Clear wild undergrowth patch beside dug parit for nursery & livestock corral
    flora.sinkAroundParit(cx, cz, 8.2);
    const loader = new GLTFLoader();

    const nurserySpecs: { url: string; ox: number; oz: number; yaw: number; col?: [number, number, number] }[] = [
      { url: '/assets/agronomy/nursery_planter_bed.glb', ox: -3.4, oz: -2.4, yaw: 0.12, col: [0.6, 0.35, 0.38] },
      { url: '/assets/agronomy/nursery_planter_bed.glb', ox: -3.4, oz: -0.6, yaw: 0.06, col: [0.6, 0.35, 0.38] },
      { url: '/assets/agronomy/nursery_polybag_tray.glb', ox: -1.6, oz: -2.2, yaw: -0.35 },
      { url: '/assets/agronomy/compost_sack_25kg.glb', ox: -0.3, oz: -2.8, yaw: 0.5 },
      { url: '/assets/agronomy/dolomite_sack_50kg.glb', ox: 0.8, oz: -2.7, yaw: -0.25 },
      { url: '/assets/agronomy/watering_can_gembor_10l.glb', ox: -2.1, oz: -0.5, yaw: 0.9 },
      { url: '/assets/agronomy/seed_bank_crate_32.glb', ox: -1.1, oz: -0.9, yaw: 0.18 },
      { url: '/assets/agronomy/wooden_feed_bucket.glb', ox: 2.3, oz: -1.6, yaw: 0.3 },
      { url: '/assets/livestock/feed_trough_and_sack.glb', ox: 2.8, oz: 0.2, yaw: 0.2, col: [0.85, 0.2, 0.22] },
    ];

    for (const spec of nurserySpecs) {
      try {
        const obj = await this.loadModel(loader, spec.url);
        obj.traverse((o: any) => {
          if (o.isMesh) {
            o.castShadow = true;
            o.receiveShadow = true;
          }
        });
        const wx = cx + spec.ox;
        const wz = cz + spec.oz;
        const wy = terrain.sampleHeight(wx, wz);
        obj.position.set(wx, wy, wz);
        obj.rotation.y = spec.yaw;
        this.group.add(obj);
        if (spec.col) {
          physics.addStaticBoxCollider(wx, wy, wz, spec.col[0], spec.col[1], spec.col[2]);
        }
      } catch (err) {
        console.warn('Farm prop load failed:', spec.url, err);
      }
    }

    // Kalbar Livestock flock (autonomous wandering/grazing)
    const animals: { url: string; ox: number; oz: number; yaw: number; speed: number; rad: number }[] = [
      { url: '/assets/livestock/sapi_bali.glb', ox: 1.5, oz: 3.1, yaw: 0.85, speed: 0.42, rad: 3.2 },
      { url: '/assets/livestock/sapi_bali.glb', ox: -1.4, oz: 3.6, yaw: -0.5, speed: 0.38, rad: 3.0 },
      { url: '/assets/livestock/kambing_kacang.glb', ox: 3.9, oz: 2.4, yaw: 2.1, speed: 0.58, rad: 2.8 },
      { url: '/assets/livestock/kambing_kacang.glb', ox: 2.7, oz: 4.5, yaw: -1.4, speed: 0.55, rad: 2.8 },
      { url: '/assets/livestock/ayam_kampung.glb', ox: -0.2, oz: 1.6, yaw: 0.3, speed: 0.72, rad: 2.5 },
      { url: '/assets/livestock/ayam_kampung.glb', ox: 0.9, oz: 1.0, yaw: 2.5, speed: 0.68, rad: 2.5 },
      { url: '/assets/livestock/ayam_kampung.glb', ox: -0.9, oz: 2.2, yaw: 1.2, speed: 0.75, rad: 2.5 },
      { url: '/assets/livestock/itik_alabio.glb', ox: -3.2, oz: 2.1, yaw: 0.6, speed: 0.56, rad: 2.4 },
      { url: '/assets/livestock/itik_alabio.glb', ox: -2.4, oz: 2.7, yaw: 1.8, speed: 0.54, rad: 2.4 },
    ];

    for (let i = 0; i < animals.length; i++) {
      const a = animals[i];
      try {
        const obj = await this.loadModel(loader, a.url);
        obj.traverse((o: any) => {
          if (o.isMesh) {
            o.castShadow = true;
            o.receiveShadow = true;
            if (o.material && !String(o.material.name || '').toLowerCase().includes('eye')) {
              const m = o.material.clone ? o.material.clone() : o.material;
              m.roughness = 0.94;
              m.roughnessMap = null;
              m.metalness = 0.0;
              m.envMapIntensity = 0.35;
              m.needsUpdate = true;
              o.material = m;
            }
          }
        });
        const wx = cx + a.ox;
        const wz = cz + a.oz;
        obj.position.set(wx, terrain.sampleHeight(wx, wz), wz);
        obj.rotation.y = a.yaw;
        this.group.add(obj);
        this.livestock.push({
          obj,
          homeX: wx,
          homeZ: wz,
          x: wx,
          z: wz,
          targetX: wx + 0.5,
          targetZ: wz - 0.3,
          speedMs: a.speed,
          wanderRadius: a.rad,
          phase: i * 1.17,
          waitTimer: 0.6 + (i % 3) * 0.7,
        });
      } catch (err) {
        console.warn('Livestock load failed:', a.url, err);
      }
    }

    this.farmDeployed = true;
  }

  async deployParitAquaculture(cx: number, cz: number, scene: any, terrain: DiggableTerrain): Promise<void> {
    if (this.paritStocked) return;
    this.aquaGroup.name = 'AlterraParitAquaculture';
    scene.add(this.aquaGroup);
    const loader = new GLTFLoader();

    // Place 2.40 m Kalbar fishing rod on the western bank of the dug parit
    try {
      const rod = await this.loadModel(loader, '/assets/livestock/fishing_rod_joran_240cm.glb');
      rod.traverse((o: any) => {
        if (o.isMesh) {
          o.castShadow = true;
          o.receiveShadow = true;
        }
      });
      const rx = cx - 4.2;
      const rz = cz + 6.5;
      rod.position.set(rx, terrain.sampleHeight(rx, rz), rz);
      rod.rotation.y = 0.68;
      this.aquaGroup.add(rod);
    } catch (err) {
      console.warn('Fishing rod load failed:', err);
    }

    // Stock patrolling schools of Lele, Nila & Patin (hide studio display board!)
    for (let i = 0; i < 4; i++) {
      try {
        const fishGrp = await this.loadModel(loader, '/assets/livestock/fish_trio_kalbar.glb');
        fishGrp.traverse((o: any) => {
          if (o.isMesh) {
            const mname = String(o.material?.name || '').toLowerCase();
            if (mname.includes('board') || String(o.name || '').toLowerCase().includes('board')) {
              o.visible = false;
            }
          }
        });
        const fz = cz - 4 + i * 4.8;
        const fx = cx + Math.sin(fz * 0.14) * 1.5;
        fishGrp.position.set(fx, terrain.waterTableM - 0.045, fz);
        fishGrp.scale.setScalar(1.45);
        this.aquaGroup.add(fishGrp);
        this.fish.push({
          obj: fishGrp,
          cx: fx,
          cz: fz,
          rx: 1.25,
          rz: 2.0,
          angle: i * 1.55,
          speed: 0.52 + (i % 2) * 0.22,
          depthY: terrain.waterTableM - 0.045,
        });
      } catch (err) {
        console.warn('Fish load failed:', err);
      }
    }

    // Floating red-white bobber + catenary fishing line visual
    this.bobber = new Mesh(
      new SphereGeometry(0.065, 10, 10),
      new MeshStandardMaterial({ color: 0xe63a2a, roughness: 0.35 })
    );
    this.bobber.visible = false;
    this.aquaGroup.add(this.bobber);

    const lineGeo = new BufferGeometry().setFromPoints([new Vector3(), new Vector3()]);
    this.castLine = new Line(lineGeo, new LineBasicMaterial({ color: 0xd8e8e0, transparent: true, opacity: 0.72 }));
    this.castLine.visible = false;
    this.aquaGroup.add(this.castLine);

    this.paritStocked = true;
  }

  applyDolomiteLiming(kg = 12.0): number {
    this.soilPh = FarmAndAquacultureSandbox.applyDolomitePh(this.soilPh, kg);
    return this.soilPh;
  }

  castFishingLine(px: number, py: number, pz: number, facingYaw: number, waterTableM: number): number {
    this.castOrigin.set(px, py + 1.55, pz);
    this.castPos.copy(this.castOrigin);
    const v0 = 13.5;
    const elev = 0.52;
    this.castVel.set(
      Math.sin(facingYaw) * Math.cos(elev) * v0,
      Math.sin(elev) * v0,
      Math.cos(facingYaw) * Math.cos(elev) * v0
    );
    this.lastCastRangeM = FarmAndAquacultureSandbox.simulateCastRangeM(v0, (elev * 180) / Math.PI);
    this.castState = 'airborne';
    this.castFloatTimer = 0;
    if (this.bobber) {
      this.bobber.visible = true;
      this.bobber.position.copy(this.castPos);
    }
    if (this.castLine) this.castLine.visible = true;
    void waterTableM;
    return this.lastCastRangeM;
  }

  update(dt: number, terrain: DiggableTerrain): void {
    // Update grazing livestock agents
    for (const a of this.livestock) {
      a.phase += dt * 3.8;
      if (a.waitTimer > 0) {
        a.waitTimer -= dt;
        // Subtle breathing & grazing pitch bob
        a.obj.rotation.x = Math.sin(a.phase * 0.6) * 0.02;
        if (a.waitTimer <= 0) {
          const ang = Math.random() * Math.PI * 2;
          const r = 0.5 + Math.random() * a.wanderRadius;
          a.targetX = a.homeX + Math.cos(ang) * r;
          a.targetZ = a.homeZ + Math.sin(ang) * r;
        }
      } else {
        const dx = a.targetX - a.x;
        const dz = a.targetZ - a.z;
        const dist = Math.hypot(dx, dz);
        if (dist < 0.25) {
          a.waitTimer = 1.6 + Math.random() * 2.5;
        } else {
          const step = Math.min(dist, a.speedMs * dt);
          a.x += (dx / dist) * step;
          a.z += (dz / dist) * step;
          const targetYaw = Math.atan2(dx, dz);
          a.obj.rotation.y += Math.sin(targetYaw - a.obj.rotation.y) * Math.min(1, dt * 4.5);
          a.obj.rotation.x = 0;
          const gy = terrain.sampleHeight(a.x, a.z);
          a.obj.position.set(a.x, gy + Math.abs(Math.sin(a.phase)) * 0.015, a.z);
        }
      }
    }

    // Update patrolling fish inside dug parit
    for (const f of this.fish) {
      f.angle += f.speed * dt;
      const nx = f.cx + Math.cos(f.angle) * f.rx;
      const nz = f.cz + Math.sin(f.angle) * f.rz;
      const tx = -Math.sin(f.angle) * f.rx;
      const tz = Math.cos(f.angle) * f.rz;
      f.obj.position.set(nx, f.depthY + Math.sin(f.angle * 3.0) * 0.025, nz);
      f.obj.rotation.y = Math.atan2(tx, tz);
    }

    // Update ballistic fishing bobber (real quadratic aerodynamic drag + Archimedes float)
    if (this.castState === 'airborne' && this.bobber && this.castLine) {
      const m = 0.045;
      const spd = this.castVel.length();
      const fd = 0.5 * RHO_AIR * 0.47 * 0.0005 * spd * spd;
      if (spd > 1e-4) {
        this.castVel.x -= (fd * (this.castVel.x / spd) * dt) / m;
        this.castVel.y -= (fd * (this.castVel.y / spd) * dt) / m;
        this.castVel.z -= (fd * (this.castVel.z / spd) * dt) / m;
      }
      this.castVel.y -= GRAVITY * dt;
      this.castPos.addScaledVector(this.castVel, dt);
      if (this.castPos.y <= terrain.waterTableM + 0.02) {
        this.castPos.y = terrain.waterTableM + 0.02;
        this.castState = 'floating';
        this.castFloatTimer = 3.2;
      }
      this.bobber.position.copy(this.castPos);
      this.updateCastLine();
    } else if (this.castState === 'floating' && this.bobber) {
      this.castFloatTimer -= dt;
      this.bobber.position.y = terrain.waterTableM + 0.02 + Math.sin(performance.now() * 0.008) * 0.025;
      this.updateCastLine();
      if (this.castFloatTimer <= 0) {
        this.castState = 'idle';
        this.totalFishCaught += 1;
        this.bobber.visible = false;
        if (this.castLine) this.castLine.visible = false;
      }
    }
  }

  private updateCastLine(): void {
    if (!this.castLine) return;
    const pos = this.castLine.geometry.attributes.position as any;
    pos.setXYZ(0, this.castOrigin.x, this.castOrigin.y, this.castOrigin.z);
    pos.setXYZ(1, this.castPos.x, this.castPos.y, this.castPos.z);
    pos.needsUpdate = true;
  }
}
