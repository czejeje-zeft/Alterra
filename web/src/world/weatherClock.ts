import { BufferAttribute, BufferGeometry, Color, DirectionalLight, HemisphereLight, LineBasicMaterial, LineSegments } from 'three/webgpu';
import * as SunCalc from 'suncalc';

const LAT = -0.2721116;
const LON = 109.3026929;

export type WeatherMode = 'auto' | 'clear' | 'rain';

export class WeatherClock {
  sunLight: any;
  hemiLight: any;
  timeScale = 1.0;
  weatherMode: WeatherMode = 'clear';
  simUnixMs = new Date('2026-06-21T03:00:00Z').getTime(); // 10:00 WIB bright morning sunlight!
  rainMmHr = 0;
  windSpeedMs = 2.1;
  sunAltDeg = 45;
  weatherLabel = 'Cerah Tropis';
  private rainLines: any = null;
  private rainCount = 900;
  private rainPos = new Float32Array(900 * 6);
  private scene: any;

  async init(scene: any, isSoftwareRenderer = false): Promise<void> {
    this.scene = scene;
    // Equatorial sun key light with crisp shadow map
    const shadowSize = isSoftwareRenderer ? 1024 : 2048;
    this.sunLight = new DirectionalLight(0xfff1d6, 3.1);
    this.sunLight.position.set(35, 58, 28);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.width = shadowSize;
    this.sunLight.shadow.mapSize.height = shadowSize;
    this.sunLight.shadow.camera.near = 2;
    this.sunLight.shadow.camera.far = 140;
    const d = 30;
    this.sunLight.shadow.camera.left = -d;
    this.sunLight.shadow.camera.right = d;
    this.sunLight.shadow.camera.top = d;
    this.sunLight.shadow.camera.bottom = -d;
    this.sunLight.shadow.bias = -0.0005;
    scene.add(this.sunLight);
    scene.add(this.sunLight.target);

    // Lush humid equatorial skylight/ground bounce hemisphere fill (zero black shadows!)
    this.hemiLight = new HemisphereLight(0xcbe0d8, 0x3b3123, 1.05);
    scene.add(this.hemiLight);

    // Instanced rain streaks around camera
    const rg = new BufferGeometry();
    for (let i = 0; i < this.rainCount; i++) {
      const rx = (Math.random() - 0.5) * 32;
      const ry = Math.random() * 18;
      const rz = (Math.random() - 0.5) * 32;
      this.rainPos[i * 6] = rx; this.rainPos[i * 6 + 1] = ry; this.rainPos[i * 6 + 2] = rz;
      this.rainPos[i * 6 + 3] = rx; this.rainPos[i * 6 + 4] = ry - 0.65; this.rainPos[i * 6 + 5] = rz;
    }
    rg.setAttribute('position', new BufferAttribute(this.rainPos, 3));
    const rm = new LineBasicMaterial({ color: 0xcfe0e8, transparent: true, opacity: 0.42 });
    this.rainLines = new LineSegments(rg, rm);
    this.rainLines.visible = false;
    scene.add(this.rainLines);

    try {
      await fetch('/data/bintang_mas_climate_profile.json');
    } catch { /* non-fatal */ }
    this.update(0, { x: 0, y: 2, z: 0 });
  }

  update(dt: number, anchorPos: { x: number; y: number; z: number }): void {
    this.simUnixMs += dt * this.timeScale * 1000;
    const now = new Date(this.simUnixMs);
    const sp = SunCalc.getPosition(now, LAT, LON);
    const alt = sp.altitude;
    this.sunAltDeg = (alt * 180) / Math.PI;
    const dist = 70;
    const sx = Math.cos(alt) * Math.sin(sp.azimuth) * dist;
    const sy = Math.max(8, Math.sin(alt) * dist);
    const sz = Math.cos(alt) * Math.cos(sp.azimuth) * dist;

    this.sunLight.position.set(anchorPos.x + sx, anchorPos.y + sy, anchorPos.z + sz);
    this.sunLight.target.position.set(anchorPos.x, anchorPos.y, anchorPos.z);

    if (this.weatherMode === 'rain') {
      this.rainMmHr = 16.5;
      this.windSpeedMs = 6.8;
      this.weatherLabel = 'Hujan Deras Kalbar';
    } else if (this.weatherMode === 'clear') {
      this.rainMmHr = 0;
      this.windSpeedMs = 2.0;
      this.weatherLabel = 'Cerah Tropis';
    } else {
      const wave = Math.sin(this.simUnixMs / 3600000 * 0.65);
      this.rainMmHr = wave > 0.45 ? (wave - 0.45) * 28.0 : 0;
      this.windSpeedMs = 2.1 + (this.rainMmHr > 0 ? 4.2 : 0.8 * Math.max(0, wave));
      this.weatherLabel = this.rainMmHr > 4 ? 'Hujan Konvektif' : wave > 0 ? 'Berawan Lembap' : 'Cerah Tropis';
    }

    const dayFactor = Math.max(0.18, Math.min(1.0, (this.sunAltDeg + 6) / 48));
    const rainDim = this.rainMmHr > 2 ? 0.55 : 1.0;
    this.sunLight.intensity = 3.8 * dayFactor * rainDim;
    this.sunLight.color = new Color(this.sunAltDeg < 18 ? 0xffb36b : 0xffe4b8);
    this.hemiLight.color = new Color(0xa9c4b8);
    this.hemiLight.groundColor = new Color(0x262b1c);
    this.hemiLight.intensity = (0.48 + 0.24 * dayFactor) * (this.rainMmHr > 2 ? 0.85 : 1.0);
    if (this.scene.fog) {
      this.scene.fog.density = this.rainMmHr > 2 ? 0.019 : 0.0115;
      this.scene.fog.color.setHex(this.rainMmHr > 2 ? 0x3b4840 : 0x4c5e4e);
    }

    if (this.rainLines) {
      this.rainLines.visible = this.rainMmHr > 0.5;
      if (this.rainLines.visible) {
        this.rainLines.position.set(anchorPos.x, anchorPos.y, anchorPos.z);
        const attr = this.rainLines.geometry.attributes.position as any;
        const fall = 19.0 * dt;
        for (let i = 0; i < this.rainCount; i++) {
          let y = this.rainPos[i * 6 + 1] - fall;
          if (y < -2.0) y = 16.0;
          this.rainPos[i * 6 + 1] = y;
          this.rainPos[i * 6 + 4] = y - 0.72;
        }
        attr.needsUpdate = true;
      }
    }
  }

  getWibTimeString(): string {
    const wib = new Date(this.simUnixMs + 7 * 3600 * 1000);
    const hh = String(wib.getUTCHours()).padStart(2, '0');
    const mm = String(wib.getUTCMinutes()).padStart(2, '0');
    const ss = String(wib.getUTCSeconds()).padStart(2, '0');
    return `${hh}:${mm}:${ss} WIB`;
  }
}
