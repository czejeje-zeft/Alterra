import RAPIER from '@dimforge/rapier3d-compat';

export const GRAVITY = 9.80665;
export const RHO_AIR = 1.225;
export const RHO_WATER = 998.2;
export const PHYSICS_DT = 1 / 120;

export class SiPhysicsWorld {
  world: any;
  terrainCollider: any = null;
  playerBody: any = null;
  playerCollider: any = null;
  private accumulator = 0;

  async init(): Promise<void> {
    await RAPIER.init();
    this.world = new RAPIER.World({ x: 0, y: -GRAVITY, z: 0 });
    this.world.timestep = PHYSICS_DT;
  }

  updateTerrainHeightfield(heights: Float32Array, res: number, sizeM: number): void {
    if (this.terrainCollider) {
      this.world.removeCollider(this.terrainCollider, true);
      this.terrainCollider = null;
    }
    // Rapier heightfield expects column-major (nrows = Z, ncols = X)
    const nrows = res - 1;
    const ncols = res - 1;
    const hf = new Float32Array(res * res);
    for (let x = 0; x < res; x++) {
      for (let z = 0; z < res; z++) {
        hf[x * res + z] = heights[z * res + x];
      }
    }
    const desc = RAPIER.ColliderDesc.heightfield(nrows, ncols, hf, { x: sizeM, y: 1.0, z: sizeM });
    desc.setFriction(0.85);
    this.terrainCollider = this.world.createCollider(desc);
  }

  addSolidTrunkCollider(x: number, yBase: number, z: number, radiusM: number, heightM: number): any {
    const body = this.world.createRigidBody(
      RAPIER.RigidBodyDesc.fixed().setTranslation(x, yBase + heightM * 0.5, z)
    );
    const col = RAPIER.ColliderDesc.cylinder(heightM * 0.5, Math.max(0.08, radiusM));
    col.setFriction(0.7);
    this.world.createCollider(col, body);
    return body;
  }

  addStaticBoxCollider(x: number, yBase: number, z: number, hx: number, hy: number, hz: number): any {
    const body = this.world.createRigidBody(
      RAPIER.RigidBodyDesc.fixed().setTranslation(x, yBase + hy, z)
    );
    const col = RAPIER.ColliderDesc.cuboid(Math.max(0.05, hx), Math.max(0.05, hy), Math.max(0.05, hz));
    col.setFriction(0.75);
    this.world.createCollider(col, body);
    return body;
  }

  removeRigidBody(body: any): void {
    if (body) {
      this.world.removeRigidBody(body);
    }
  }

  createPlayerBody(x: number, yFoot: number, z: number): void {
    // 1.75 m tall, 75 kg Indonesian Explorer capsule (half-height 0.575, radius 0.30)
    const bodyDesc = RAPIER.RigidBodyDesc.dynamic()
      .setTranslation(x, yFoot + 0.875, z)
      .lockRotations()
      .setLinearDamping(0.0);
    this.playerBody = this.world.createRigidBody(bodyDesc);
    const colDesc = RAPIER.ColliderDesc.capsule(0.575, 0.30)
      .setMass(75.0)
      .setFriction(0.2);
    this.playerCollider = this.world.createCollider(colDesc, this.playerBody);
  }

  step(frameDt: number): void {
    this.accumulator += Math.min(frameDt, 0.05);
    while (this.accumulator >= PHYSICS_DT) {
      this.world.step();
      this.accumulator -= PHYSICS_DT;
    }
  }

  static quadraticDragForce(speed: number, cd: number, areaM2: number): number {
    return 0.5 * RHO_AIR * cd * areaM2 * speed * speed;
  }
}
