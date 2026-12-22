import type { ActiveTool } from '../player/explorerController';
import type { WeatherMode } from '../world/weatherClock';

export type CameraPreset = 'explorer' | 'forest' | 'parit' | 'konstruksi' | 'ternak';

export interface HudCallbacks {
  onToolChange: (t: ActiveTool) => void;
  onAction: () => void;
  onTimeScale: (s: number) => void;
  onWeatherMode: (m: WeatherMode) => void;
  onCameraPreset: (p: CameraPreset) => void;
}

export class AlterraHud {
  private root: HTMLElement;
  private elFps!: HTMLElement;
  private elElev!: HTMLElement;
  private elClock!: HTMLElement;
  private elWeather!: HTMLElement;
  private elSoil!: HTMLElement;
  private elTimber!: HTMLElement;
  private elConcrete!: HTMLElement;
  private elPh!: HTMLElement;
  private elFish!: HTMLElement;
  private toolBtns: Record<string, HTMLButtonElement> = {};

  constructor(container: HTMLElement, backendName: string, totalFlora: number, cb: HudCallbacks) {
    this.root = document.createElement('div');
    this.root.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:20;display:flex;flex-direction:column;justify-content:space-between;padding:14px;';
    this.root.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
        <div style="pointer-events:auto;background:rgba(10,18,14,0.74);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:10px 14px;min-width:265px;">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <span style="font-weight:700;letter-spacing:0.1em;font-size:14px;color:#dff2e4;">ALTERRA</span>
            <span style="font-size:11px;font-weight:600;padding:2px 7px;border-radius:99px;background:rgba(68,184,122,0.22);color:#8cecb4;border:1px solid rgba(110,220,160,0.4);">${backendName} · W2</span>
            <span id="hud-fps" style="margin-left:auto;font-size:11px;color:#b8cfc0;">-- FPS</span>
          </div>
          <div style="font-size:11px;color:#a5c2af;line-height:1.45;">
            -0.2721° S, 109.3027° E · Bintang Mas, Kalbar<br/>
            Parcel: <b>64,630 m²</b> · <span style="color:#86dfb0;">0 Pre-built Structures</span> · ${totalFlora} Wild Flora
          </div>
          <div style="margin-top:6px;padding-top:6px;border-top:1px solid rgba(255,255,255,0.09);font-size:11px;color:#d6e6dc;display:flex;gap:12px;">
            <span id="hud-elev">Elev: -- m</span>
            <span>Air Tanah: <b>1.10 m</b></span>
          </div>
        </div>

        <div style="pointer-events:auto;background:rgba(10,18,14,0.74);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:10px 14px;text-align:right;">
          <div id="hud-clock" style="font-weight:700;font-size:14px;color:#e6f2ea;">10:00:00 WIB</div>
          <div id="hud-weather" style="font-size:11px;color:#9fc2ad;margin-bottom:6px;">Cerah Tropis</div>
          <div style="display:flex;gap:4px;justify-content:flex-end;margin-bottom:5px;">
            <button data-ts="1" class="a-btn">1×</button>
            <button data-ts="60" class="a-btn">60×</button>
            <button data-ts="600" class="a-btn">600×</button>
          </div>
          <div style="display:flex;gap:4px;justify-content:flex-end;">
            <button data-wm="clear" class="a-btn">Cerah</button>
            <button data-wm="rain" class="a-btn">Hujan</button>
            <button data-wm="auto" class="a-btn">ERA5</button>
          </div>
        </div>
      </div>

      <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;">
        <div style="pointer-events:auto;background:rgba(10,18,14,0.74);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:8px 10px;display:flex;gap:5px;align-items:center;flex-wrap:wrap;">
          <button id="tool-explore" class="a-btn">1 · Jelajah</button>
          <button id="tool-parang" class="a-btn">2 · Parang</button>
          <button id="tool-cangkul" class="a-btn">3 · Cangkul</button>
          <button id="tool-excavator" class="a-btn">4 · Alat Berat</button>
          <button id="tool-kebun" class="a-btn">5 · Kebun</button>
          <button id="tool-pancing" class="a-btn">6 · Pancing</button>
          <button id="btn-act" class="a-btn a-accent">Aksi [E]</button>
          <div style="margin-left:6px;padding-left:8px;border-left:1px solid rgba(255,255,255,0.12);font-size:10.5px;color:#cce0d3;line-height:1.35;">
            <span id="hud-soil">Galian: 0 kg</span> · <span id="hud-timber">Kayu: 0 kg</span><br/>
            <span id="hud-concrete">Beton: 0 kg</span> · <span id="hud-ph">pH: 3.8</span> · <span id="hud-fish">Ikan: 0</span>
          </div>
        </div>

        <div style="pointer-events:auto;background:rgba(10,18,14,0.74);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:8px 10px;display:flex;gap:5px;flex-wrap:wrap;">
          <button data-cam="explorer" class="a-btn">Explorer</button>
          <button data-cam="forest" class="a-btn">Eye-Level Hutan</button>
          <button data-cam="parit" class="a-btn a-accent">Demo Parit</button>
          <button data-cam="konstruksi" class="a-btn a-accent">Demo Konstruksi</button>
          <button data-cam="ternak" class="a-btn a-accent">Demo Kebun &amp; Ternak</button>
        </div>
      </div>
    `;

    const style = document.createElement('style');
    style.textContent = `
      .a-btn {
        background: rgba(255,255,255,0.09); color: #dcece1; border: 1px solid rgba(255,255,255,0.16);
        border-radius: 7px; padding: 5px 8px; font-size: 11px; font-weight: 600; cursor: pointer;
        transition: background 0.15s ease, border-color 0.15s ease;
      }
      .a-btn:hover { background: rgba(110,210,150,0.22); border-color: rgba(130,225,165,0.5); }
      .a-btn.active, .a-accent { background: rgba(58,168,108,0.34); border-color: rgba(118,230,164,0.65); color: #effcf3; }
    `;
    document.head.appendChild(style);
    container.appendChild(this.root);

    this.elFps = this.root.querySelector('#hud-fps')!;
    this.elElev = this.root.querySelector('#hud-elev')!;
    this.elClock = this.root.querySelector('#hud-clock')!;
    this.elWeather = this.root.querySelector('#hud-weather')!;
    this.elSoil = this.root.querySelector('#hud-soil')!;
    this.elTimber = this.root.querySelector('#hud-timber')!;
    this.elConcrete = this.root.querySelector('#hud-concrete')!;
    this.elPh = this.root.querySelector('#hud-ph')!;
    this.elFish = this.root.querySelector('#hud-fish')!;

    for (const k of ['explore', 'parang', 'cangkul', 'excavator', 'kebun', 'pancing'] as ActiveTool[]) {
      const btn = this.root.querySelector(`#tool-${k}`) as HTMLButtonElement;
      this.toolBtns[k] = btn;
      btn.onclick = () => { this.setActiveTool(k); cb.onToolChange(k); };
    }
    this.setActiveTool('explore');

    (this.root.querySelector('#btn-act') as HTMLButtonElement).onclick = () => cb.onAction();
    this.root.querySelectorAll('[data-ts]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onTimeScale(Number((b as HTMLElement).dataset.ts));
    });
    this.root.querySelectorAll('[data-wm]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onWeatherMode((b as HTMLElement).dataset.wm as WeatherMode);
    });
    this.root.querySelectorAll('[data-cam]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onCameraPreset((b as HTMLElement).dataset.cam as CameraPreset);
    });
  }

  setActiveTool(t: ActiveTool): void {
    Object.entries(this.toolBtns).forEach(([k, b]) => b.classList.toggle('active', k === t));
  }

  update(
    fps: number,
    elevM: number,
    clock: string,
    weather: string,
    soilKg: number,
    timberKg: number,
    concreteKg: number,
    soilPh: number,
    fishCaught: number,
    tool: ActiveTool
  ): void {
    this.elFps.textContent = `${Math.round(fps)} FPS`;
    this.elElev.innerHTML = `Elev: <b>${elevM.toFixed(2)} m</b>`;
    this.elClock.textContent = clock;
    this.elWeather.textContent = weather;
    this.elSoil.textContent = `Galian: ${Math.round(soilKg).toLocaleString('id-ID')} kg`;
    this.elTimber.textContent = `Kayu: ${Math.round(timberKg).toLocaleString('id-ID')} kg`;
    this.elConcrete.textContent = `Beton: ${Math.round(concreteKg).toLocaleString('id-ID')} kg`;
    this.elPh.textContent = `pH: ${soilPh.toFixed(1)}`;
    this.elFish.textContent = `Ikan: ${fishCaught}`;
    this.setActiveTool(tool);
  }
}
