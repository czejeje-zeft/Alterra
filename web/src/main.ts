import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { createWebGPUContext } from './engine/webgpuRenderer';
import { SiPhysicsWorld } from './physics/siPhysics';
import { DiggableTerrain } from './world/diggableTerrain';
import { PeatWaterSurface } from './world/peatWater';
import { KalbarFloraManager } from './world/kalbarFlora';
import { WeatherClock } from './world/weatherClock';
import { SiteConstructionSandbox } from './world/siteSandbox';
import { FarmAndAquacultureSandbox } from './world/farmSandbox';
import { ExplorerController } from './player/explorerController';
import { AlterraHud, type CameraPreset } from './ui/hud';

const setLoading = (msg: string, pct: number) => {
  const s = document.getElementById('load-status');
  const f = document.getElementById('load-fill');
  if (s) s.textContent = msg;
  if (f) f.style.width = `${pct}%`;
};

async function boot() {
  const app = document.getElementById('app')!;
  setLoading('Initializing WebGPU renderer & Poly Haven HDRI…', 10);
  const ctx = await createWebGPUContext(app);

  setLoading('Starting 120 Hz Rapier3D SI Physics…', 20);
  const physics = new SiPhysicsWorld();
  await physics.init();

  setLoading('Loading bare-earth Bintang Mas DTM & 4 scanned soils…', 30);
  const terrain = new DiggableTerrain();
  await terrain.load(ctx.scene);
  physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);

  const water = new PeatWaterSurface();
  await water.init(ctx.scene, terrain.sizeM, terrain.waterTableM);

  const weather = new WeatherClock();
  await weather.init(ctx.scene, ctx.isSoftwareRenderer);

  const flora = new KalbarFloraManager();
  await flora.load(ctx.scene, terrain, physics, setLoading, ctx.isSoftwareRenderer);

  setLoading('Loading 175 cm MPFB2 Explorer Avatar (5 CMU mocap clips)…', 85);
  const player = new ExplorerController();
  await player.load(ctx.scene, terrain, physics);

  // Wave 2 lazy-loaded sandboxes (ZERO pre-built structures on initial boot!)
  const siteSandbox = new SiteConstructionSandbox();
  const farmSandbox = new FarmAndAquacultureSandbox();

  const controls = new OrbitControls(ctx.camera, ctx.renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.maxPolarAngle = Math.PI * 0.49;
  controls.minDistance = 1.6;
  controls.maxDistance = 42.0;

  let cameraMode: CameraPreset = 'explorer';
  let paritDug = false;

  const ensureParitDug = async () => {
    if (!paritDug) {
      // Excavate an authentic 36 m S-shaped Kalbar drainage parit exposing Borneo groundwater!
      for (let z = -10; z >= -46; z -= 2.5) {
        const cx = 8.0 + Math.sin(z * 0.14) * 2.2;
        terrain.excavate(cx, z, 6.2, 2.15);
        flora.sinkAroundParit(cx, z, 5.2);
      }
      physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);
      paritDug = true;
    }
    await farmSandbox.deployParitAquaculture(8.0, -24.0, ctx.scene, terrain);
  };

  const setPreset = async (preset: CameraPreset) => {
    cameraMode = preset;
    if (preset === 'explorer') {
      const py = terrain.sampleHeight(player.position.x, player.position.z);
      controls.target.set(player.position.x, py + 1.15, player.position.z);
      ctx.camera.position.set(player.position.x + 1.1, py + 1.68, player.position.z + 3.8);
    } else if (preset === 'forest') {
      const fy = terrain.sampleHeight(0, -2.2);
      controls.target.set(-1.6, fy + 2.6, -24.0);
      ctx.camera.position.set(0.0, fy + 2.05, -2.2);
    } else if (preset === 'parit') {
      await ensureParitDug();
      controls.target.set(8.2, 1.05, -24.0);
      ctx.camera.position.set(6.4, 3.25, -8.5);
    } else if (preset === 'konstruksi') {
      const sx = -13.5;
      const sz = -10.5;
      await siteSandbox.deploySite(sx, sz, ctx.scene, terrain, flora, physics);
      const sy = terrain.sampleHeight(sx, sz);
      controls.target.set(sx + 0.1, sy + 1.05, sz - 0.8);
      ctx.camera.position.set(sx + 6.8, sy + 3.4, sz + 7.2);
    } else if (preset === 'ternak') {
      const fx = 19.6;
      const fz = -20.0;
      await ensureParitDug();
      await farmSandbox.deployFarm(fx, fz, ctx.scene, terrain, flora, physics);
      const fy = terrain.sampleHeight(fx, fz);
      controls.target.set(fx, fy + 0.72, fz + 0.6);
      ctx.camera.position.set(fx + 5.8, fy + 2.75, fz + 8.4);
    }
    controls.update();
  };

  const performAction = async () => {
    const fx = player.position.x + Math.sin(player.facingYaw) * 2.2;
    const fz = player.position.z + Math.cos(player.facingYaw) * 2.2;
    if (player.activeTool === 'parang') {
      player.triggerToolAction('parang');
      flora.clearNearest(fx, fz, 4.5);
    } else if (player.activeTool === 'cangkul') {
      player.triggerToolAction('cangkul');
      terrain.excavate(fx, fz, 4.5, 0.72);
      physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);
    } else if (player.activeTool === 'excavator') {
      player.triggerToolAction('excavator');
      await siteSandbox.deploySite(-13.5, -10.5, ctx.scene, terrain, flora, physics);
      siteSandbox.operateAction(player.position.x, player.position.z, player.facingYaw, terrain, physics);
    } else if (player.activeTool === 'kebun') {
      player.triggerToolAction('kebun');
      await farmSandbox.deployFarm(19.6, -20.0, ctx.scene, terrain, flora, physics);
      farmSandbox.applyDolomiteLiming(12.0);
    } else if (player.activeTool === 'pancing') {
      player.triggerToolAction('pancing');
      await ensureParitDug();
      farmSandbox.castFishingLine(player.position.x, player.position.y, player.position.z, player.facingYaw, terrain.waterTableM);
    } else {
      player.triggerToolAction('cangkul');
      terrain.excavate(fx, fz, 4.5, 0.72);
      physics.updateTerrainHeightfield(terrain.heights, terrain.res, terrain.sizeM);
    }
  };

  window.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() === 'e') void performAction();
  });

  const hud = new AlterraHud(app, ctx.backendName, flora.totalManifestCount, {
    onToolChange: (t) => { player.activeTool = t; },
    onAction: () => { void performAction(); },
    onTimeScale: (s) => { weather.timeScale = s; },
    onWeatherMode: (m) => { weather.weatherMode = m; },
    onCameraPreset: (p) => { void setPreset(p); },
  });

  await setPreset('explorer');
  setLoading('Ready', 100);
  document.getElementById('loading-overlay')?.classList.add('hidden');
  (window as any).__alterraReady = true;
  (window as any).__alterraPreset = setPreset;
  (window as any).__alterraBackend = ctx.backendName;
  (window as any).__alterraFrames = 0;
  (window as any).__alterraRenderError = null;
  (window as any).__alterraCtx = ctx;
  (window as any).__alterraPause = (paused: boolean) => {
    ctx.renderer.setAnimationLoop(paused ? null : animate);
  };

  let lastT = performance.now();
  let fpsSmooth = 60;
  let hudTick = 0;

  const animate = (now: number) => {
    const tNow = typeof now === 'number' && now > 0 ? now : performance.now();
    const dt = Math.min(Math.max((tNow - lastT) / 1000, 0.001), 0.05);
    lastT = tNow;
    fpsSmooth = fpsSmooth * 0.92 + (1 / dt) * 0.08;

    physics.step(dt);
    player.update(dt, ctx.camera, physics, terrain);
    siteSandbox.update(dt);
    farmSandbox.update(dt, terrain);
    if (cameraMode === 'explorer') {
      controls.target.set(player.position.x, player.position.y + 1.15, player.position.z);
    }
    controls.update();

    weather.update(dt, player.position);
    water.setRainIntensity(weather.rainMmHr);
    try {
      ctx.renderer.render(ctx.scene, ctx.camera);
      (window as any).__alterraFrames += 1;
    } catch (err: any) {
      if (!(window as any).__alterraRenderError) {
        (window as any).__alterraRenderError = String(err?.message || err);
        console.error('Alterra render error:', err);
      }
    }

    hudTick += dt;
    if (hudTick > 0.1 || (window as any).__alterraFrames <= 2) {
      hudTick = 0;
      hud.update(
        fpsSmooth,
        terrain.sampleHeight(player.position.x, player.position.z),
        weather.getWibTimeString(),
        weather.weatherLabel,
        terrain.getTotalExcavatedKg(),
        flora.totalTimberKg,
        siteSandbox.totalConcreteKg,
        farmSandbox.soilPh,
        farmSandbox.totalFishCaught,
        player.activeTool
      );
    }
  };
  ctx.renderer.setAnimationLoop(animate);
}

boot().catch((err) => {
  console.error('Alterra boot failed:', err);
  setLoading(`Error: ${String(err?.message || err)}`, 100);
});
