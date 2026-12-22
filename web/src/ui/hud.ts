import type { ActiveTool } from '../player/explorerController';
import type { WeatherMode } from '../world/weatherClock';

export interface HudCallbacks {
  onToolChange: (t: ActiveTool) => void;
  onAction: () => void;
  onTimeScale: (s: number) => void;
  onWeatherMode: (m: WeatherMode) => void;
  onCameraPreset: (p: 'explorer' | 'forest' | 'parit') => void;
}

export class AlterraHud {
  private root: HTMLElement;
  private elFps!: HTMLElement;
  private elElev!: HTMLElement;
  private elClock!: HTMLElement;
  private elWeather!: HTMLElement;
  private elSoil!: HTMLElement;
  private elTimber!: HTMLElement;
  private toolBtns: Record<string, HTMLButtonElement> = {};

  constructor(container: HTMLElement, backendName: string, totalFlora: number, cb: HudCallbacks) {
    this.root = document.createElement('div');
    this.root.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:20;display:flex;flex-direction:column;justify-content:space-between;padding:16px;';
    this.root.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
        <div style="pointer-events:auto;background:rgba(10,18,14,0.72);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:10px 14px;min-width:255px;">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">
            <span style="font-weight:700;letter-spacing:0.1em;font-size:14px;color:#dff2e4;">ALTERRA</span>
            <span style="font-size:11px;font-weight:600;padding:2px 7px;border-radius:99px;background:rgba(68,184,122,0.22);color:#8cecb4;border:1px solid rgba(110,220,160,0.4);">${backendName}</span>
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

        <div style="pointer-events:auto;background:rgba(10,18,14,0.72);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:10px 14px;text-align:right;">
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

      <div style="display:flex;justify-content:space-between;align-items:flex-end;gap:12px;">
        <div style="pointer-events:auto;background:rgba(10,18,14,0.72);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:8px 10px;display:flex;gap:6px;align-items:center;">
          <button id="tool-explore" class="a-btn">1 · Jelajah</button>
          <button id="tool-parang" class="a-btn">2 · Parang</button>
          <button id="tool-cangkul" class="a-btn">3 · Cangkul</button>
          <button id="btn-act" class="a-btn a-accent">Aksi [E]</button>
          <div style="margin-left:8px;padding-left:10px;border-left:1px solid rgba(255,255,255,0.12);font-size:11px;color:#cce0d3;">
            <div id="hud-soil">Galian: 0 kg</div>
            <div id="hud-timber">Kayu: 0 kg</div>
          </div>
        </div>

        <div style="pointer-events:auto;background:rgba(10,18,14,0.72);backdrop-filter:blur(12px);border:1px solid rgba(130,200,155,0.28);border-radius:12px;padding:8px 10px;display:flex;gap:6px;">
          <button data-cam="explorer" class="a-btn">Explorer</button>
          <button data-cam="forest" class="a-btn">Eye-Level Hutan</button>
          <button data-cam="parit" class="a-btn a-accent">Demo Parit Galian</button>
        </div>
      </div>
    `;

    const style = document.createElement('style');
    style.textContent = `
      .a-btn {
        background: rgba(255,255,255,0.09); color: #dcece1; border: 1px solid rgba(255,255,255,0.16);
        border-radius: 7px; padding: 5px 9px; font-size: 11px; font-weight: 600; cursor: pointer;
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

    this.toolBtns['explore'] = this.root.querySelector('#tool-explore')!;
    this.toolBtns['parang'] = this.root.querySelector('#tool-parang')!;
    this.toolBtns['cangkul'] = this.root.querySelector('#tool-cangkul')!;
    this.setActiveTool('explore');

    this.toolBtns['explore'].onclick = () => { this.setActiveTool('explore'); cb.onToolChange('explore'); };
    this.toolBtns['parang'].onclick = () => { this.setActiveTool('parang'); cb.onToolChange('parang'); };
    this.toolBtns['cangkul'].onclick = () => { this.setActiveTool('cangkul'); cb.onToolChange('cangkul'); };
    (this.root.querySelector('#btn-act') as HTMLButtonElement).onclick = () => cb.onAction();

    this.root.querySelectorAll('[data-ts]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onTimeScale(Number((b as HTMLElement).dataset.ts));
    });
    this.root.querySelectorAll('[data-wm]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onWeatherMode((b as HTMLElement).dataset.wm as WeatherMode);
    });
    this.root.querySelectorAll('[data-cam]').forEach((b) => {
      (b as HTMLButtonElement).onclick = () => cb.onCameraPreset((b as HTMLElement).dataset.cam as any);
    });
  }

  setActiveTool(t: ActiveTool): void {
    Object.entries(this.toolBtns).forEach(([k, b]) => b.classList.toggle('active', k === t));
  }

  update(fps: number, elevM: number, clock: string, weather: string, soilKg: number, timberKg: number, tool: ActiveTool): void {
    this.elFps.textContent = `${Math.round(fps)} FPS`;
    this.elElev.innerHTML = `Elev: <b>${elevM.toFixed(2)} m</b>`;
    this.elClock.textContent = clock;
    this.elWeather.textContent = weather;
    this.elSoil.textContent = `Galian: ${Math.round(soilKg).toLocaleString('id-ID')} kg`;
    this.elTimber.textContent = `Kayu: ${Math.round(timberKg).toLocaleString('id-ID')} kg`;
    this.setActiveTool(tool);
  }
}
