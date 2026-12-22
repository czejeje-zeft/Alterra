import { AnimationMixer, LoopOnce, Vector3 } from 'three/webgpu';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import type { SiPhysicsWorld } from '../physics/siPhysics';
import type { DiggableTerrain } from '../world/diggableTerrain';

export type ActiveTool = 'explore' | 'parang' | 'cangkul' | 'excavator' | 'kebun' | 'pancing';

export class ExplorerController {
  root: any = null;
  mixer: any = null;
  actions = new Map<string, any>();
  currentAnim = '';
  activeTool: ActiveTool = 'explore';
  position = new Vector3(0, 2.2, 0);
  facingYaw = Math.PI - 0.36;
  private keys = new Set<string>();
  private actionLockTimer = 0;

  async load(scene: any, terrain: DiggableTerrain, physics: SiPhysicsWorld): Promise<void> {
    const loader = new GLTFLoader();
    const gltf = await loader.loadAsync('/assets/avatar/alterra_avatar_175cm.glb');
    this.root = gltf.scene;
    this.root.traverse((o: any) => {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = true;
      }
    });

    const startY = terrain.sampleHeight(0, 0);
    this.position.set(0, startY, 0);
    this.root.position.copy(this.position);
    this.root.rotation.y = this.facingYaw;
    scene.add(this.root);

    physics.createPlayerBody(0, startY, 0);

    // Load 5 embedded CMU optical mocap animations
    this.mixer = new AnimationMixer(this.root);
    for (const clip of gltf.animations || []) {
      const act = this.mixer.clipAction(clip);
      if (clip.name.startsWith('Tool_')) {
        act.setLoop(LoopOnce, 1);
        act.clampWhenFinished = true;
      }
      this.actions.set(clip.name, act);
    }
    this.playAnim('Idle_Natural', 0.05);

    window.addEventListener('keydown', (e) => {
      const k = e.key.toLowerCase();
      this.keys.add(k);
      if (k === '1') this.activeTool = 'explore';
      if (k === '2') this.activeTool = 'parang';
      if (k === '3') this.activeTool = 'cangkul';
      if (k === '4') this.activeTool = 'excavator';
      if (k === '5') this.activeTool = 'kebun';
      if (k === '6') this.activeTool = 'pancing';
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.key.toLowerCase()));
  }

  playAnim(name: string, fadeS = 0.22): void {
    if (this.currentAnim === name) return;
    const next = this.actions.get(name);
    if (!next) return;
    const prev = this.actions.get(this.currentAnim);
    next.reset().fadeIn(fadeS).play();
    if (prev) prev.fadeOut(fadeS);
    this.currentAnim = name;
  }

  triggerToolAction(kind: ActiveTool): void {
    this.activeTool = kind;
    this.actionLockTimer = 0.85;
    this.playAnim(kind === 'parang' || kind === 'pancing' ? 'Tool_Swing_Parang' : 'Tool_Dig_Lift', 0.14);
  }

  update(dt: number, camera: any, physics: SiPhysicsWorld, terrain: DiggableTerrain): void {
    if (!this.root || !physics.playerBody) return;

    const fwd = new Vector3();
    camera.getWorldDirection(fwd);
    fwd.y = 0;
    if (fwd.lengthSq() > 1e-4) fwd.normalize();
    const right = new Vector3().crossVectors(fwd, new Vector3(0, 1, 0)).normalize();

    const move = new Vector3();
    if (this.keys.has('w') || this.keys.has('arrowup')) move.add(fwd);
    if (this.keys.has('s') || this.keys.has('arrowdown')) move.sub(fwd);
    if (this.keys.has('d') || this.keys.has('arrowright')) move.add(right);
    if (this.keys.has('a') || this.keys.has('arrowleft')) move.sub(right);

    const running = this.keys.has('shift');
    const speed = running ? 4.4 : 1.75;
    const lv = physics.playerBody.linvel();
    const groundH = terrain.sampleHeight(this.position.x, this.position.z);
    const onGround = this.position.y <= groundH + 0.22;

    if (move.lengthSq() > 0.01 && this.actionLockTimer <= 0) {
      move.normalize();
      physics.playerBody.setLinvel({ x: move.x * speed, y: lv.y, z: move.z * speed }, true);
      const targetYaw = Math.atan2(move.x, move.z);
      let diff = targetYaw - this.facingYaw;
      while (diff > Math.PI) diff -= Math.PI * 2;
      while (diff < -Math.PI) diff += Math.PI * 2;
      this.facingYaw += diff * Math.min(1, dt * 10);
      this.playAnim(running ? 'Jog_Natural' : 'Walk_Natural', 0.22);
    } else {
      physics.playerBody.setLinvel({ x: lv.x * 0.72, y: lv.y, z: lv.z * 0.72 }, true);
      if (this.actionLockTimer <= 0) {
        this.playAnim('Idle_Natural', 0.22);
      }
    }

    if (this.keys.has(' ') && onGround) {
      physics.playerBody.setLinvel({ x: lv.x, y: 4.35, z: lv.z }, true);
    }

    const tr = physics.playerBody.translation();
    this.position.set(tr.x, tr.y - 0.875, tr.z);
    // Guard against sinking slightly on rapid terrain updates
    const minFootY = terrain.sampleHeight(this.position.x, this.position.z);
    if (this.position.y < minFootY - 0.08) {
      this.position.y = minFootY;
      physics.playerBody.setTranslation({ x: tr.x, y: minFootY + 0.875, z: tr.z }, true);
      physics.playerBody.setLinvel({ x: lv.x, y: 0, z: lv.z }, true);
    }

    this.root.position.copy(this.position);
    this.root.rotation.y = this.facingYaw;

    if (this.actionLockTimer > 0) {
      this.actionLockTimer -= dt;
    }
    this.mixer?.update(dt);
  }
}
