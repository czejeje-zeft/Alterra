import {
  BufferAttribute,
  Color,
  Mesh,
  MeshStandardNodeMaterial,
  PlaneGeometry,
  RepeatWrapping,
  SRGBColorSpace,
  TextureLoader,
} from 'three/webgpu';
import { color, float, mix, normalWorld, positionWorld, smoothstep, texture, uv, vec2, attribute } from 'three/tsl';

export interface DigResult {
  modified: boolean;
  volumeM3: number;
  massKg: number;
  exposedWater: boolean;
  minHeightM: number;
}

export class DiggableTerrain {
  res = 257;
  sizeM = 1024;
  spacingM = 4.0;
  waterTableM = 1.1;
  soilDensityKgM3 = 1600.0;
  heights = new Float32Array(257 * 257);
  origHeights = new Float32Array(257 * 257);
  mesh: any = null;
  private geo: any = null;
  private dugAttr: Float32Array = new Float32Array(257 * 257);
  private totalExcavatedKg = 0;

  async load(scene: any): Promise<void> {
    const [metaRes, binRes] = await Promise.all([
      fetch('/data/parcel_dtm_meta.json'),
      fetch('/data/parcel_dtm_257.bin'),
    ]);
    const meta = await metaRes.json();
    this.res = meta.runtime_res || 257;
    this.sizeM = meta.size_m || 1024;
    this.spacingM = this.sizeM / (this.res - 1);
    this.waterTableM = meta.water_table_m ?? 1.1;
    this.soilDensityKgM3 = meta.soil_density_kg_m3 ?? 1600.0;

    const buf = await binRes.arrayBuffer();
    this.heights = new Float32Array(buf);
    this.origHeights = new Float32Array(this.heights);
    this.dugAttr = new Float32Array(this.res * this.res);

    const geo = new PlaneGeometry(this.sizeM, this.sizeM, this.res - 1, this.res - 1);
    geo.rotateX(-Math.PI / 2);
    const pos = geo.attributes.position as any;
    const colors = new Float32Array(this.res * this.res * 3);
    for (let i = 0; i < this.res * this.res; i++) {
      pos.setY(i, this.heights[i]);
      colors[i * 3] = 0.0; // R = dug amount
      colors[i * 3 + 1] = 0.0;
      colors[i * 3 + 2] = 0.0;
    }
    geo.setAttribute('color', new BufferAttribute(colors, 3));
    geo.computeVertexNormals();
    this.geo = geo;

    // Load 4 real Poly Haven 1K scanned soil PBR sets!
    const loader = new TextureLoader();
    const loadTex = async (path: string, srgb: boolean) => {
      const t: any = await loader.loadAsync(path);
      t.wrapS = RepeatWrapping;
      t.wrapT = RepeatWrapping;
      if (srgb) t.colorSpace = SRGBColorSpace;
      t.anisotropy = 8;
      return t;
    };

    const [
      peatAlb, peatNrm, peatOrm,
      mossAlb, mossNrm, mossOrm,
      dugAlb, dugNrm, dugOrm,
      siltAlb, siltOrm,
    ] = await Promise.all([
      loadTex('/assets/textures/ground_peat_litter_albedo.jpg', true),
      loadTex('/assets/textures/ground_peat_litter_normal.jpg', false),
      loadTex('/assets/textures/ground_peat_litter_orm.jpg', false),
      loadTex('/assets/textures/ground_moss_loam_albedo.jpg', true),
      loadTex('/assets/textures/ground_moss_loam_normal.jpg', false),
      loadTex('/assets/textures/ground_moss_loam_orm.jpg', false),
      loadTex('/assets/textures/ground_dug_subsoil_albedo.jpg', true),
      loadTex('/assets/textures/ground_dug_subsoil_normal.jpg', false),
      loadTex('/assets/textures/ground_dug_subsoil_orm.jpg', false),
      loadTex('/assets/textures/ground_riverbed_silt_albedo.jpg', true),
      loadTex('/assets/textures/ground_riverbed_silt_orm.jpg', false),
    ]);

    // TSL Multi-Layer Real Photogrammetry Terrain Shader!
    const mat = new MeshStandardNodeMaterial();
    const tileUV = uv().mul(vec2(this.sizeM / 3.2, this.sizeM / 3.2));
    const macroUV = uv().mul(vec2(this.sizeM / 14.0, this.sizeM / 14.0));
    const vDug = attribute('color', 'vec3').x;

    const cPeat = texture(peatAlb, tileUV).rgb;
    const cMoss = texture(mossAlb, tileUV.mul(0.85)).rgb;
    const cDug = texture(dugAlb, tileUV.mul(1.15)).rgb;
    const cSilt = texture(siltAlb, macroUV.mul(2.5)).rgb;

    const mossMask = smoothstep(float(2.05), float(2.55), positionWorld.y);
    const slopeMask = smoothstep(float(0.92), float(0.72), normalWorld.y);
    const wetBand = smoothstep(float(this.waterTableM + 0.36), float(this.waterTableM - 0.02), positionWorld.y);
    const subMask = smoothstep(float(this.waterTableM + 0.05), float(this.waterTableM - 0.25), positionWorld.y);

    let baseCol = mix(cPeat.mul(0.54), cMoss.mul(0.62), mossMask.mul(0.68));
    const exposedClay = smoothstep(float(0.05), float(0.32), vDug.add(slopeMask.mul(0.55)));
    baseCol = mix(baseCol, cDug.mul(0.76), exposedClay);
    baseCol = mix(baseCol, cSilt.mul(0.45), subMask);
    // Darken wet capillary mudline near groundwater table
    baseCol = baseCol.mul(mix(float(1.0), float(0.40), wetBand));
    mat.colorNode = baseCol;

    const rPeat = texture(peatOrm, tileUV).g;
    const rMoss = texture(mossOrm, tileUV.mul(0.85)).g;
    const rDug = texture(dugOrm, tileUV.mul(1.15)).g;
    const rSilt = texture(siltOrm, macroUV.mul(2.5)).g;
    let rough = mix(rPeat, rMoss, mossMask.mul(0.5));
    rough = mix(rough, rDug, exposedClay);
    rough = mix(rough, rSilt, subMask);
    // Glossy sheen on wet dug parit bank edges
    mat.roughnessNode = mix(rough, float(0.14), wetBand.mul(0.88));
    mat.metalnessNode = float(0.0);

    // Tile normal map at true 1:1 metric scale (matches tileUV)
    peatNrm.repeat.set(this.sizeM / 3.2, this.sizeM / 3.2);
    const nPeat = texture(peatNrm, tileUV).rgb;
    const nDug = texture(dugNrm, tileUV.mul(1.15)).rgb;
    const nMoss = texture(mossNrm, tileUV.mul(0.85)).rgb;
    mat.normalMap = peatNrm;
    mat.normalScale.set(1.15, 1.15);
    void nPeat; void nDug; void nMoss; void color; void Color;

    this.mesh = new Mesh(geo, mat);
    this.mesh.receiveShadow = true;
    this.mesh.name = 'AlterraDiggableTerrain';
    scene.add(this.mesh);
  }

  sampleHeight(wx: number, wz: number): number {
    const gx = (wx + this.sizeM * 0.5) / this.spacingM;
    const gz = (wz + this.sizeM * 0.5) / this.spacingM;
    const x0 = Math.max(0, Math.min(this.res - 2, Math.floor(gx)));
    const z0 = Math.max(0, Math.min(this.res - 2, Math.floor(gz)));
    const tx = Math.max(0, Math.min(1, gx - x0));
    const tz = Math.max(0, Math.min(1, gz - z0));
    const h00 = this.heights[z0 * this.res + x0];
    const h10 = this.heights[z0 * this.res + x0 + 1];
    const h01 = this.heights[(z0 + 1) * this.res + x0];
    const h11 = this.heights[(z0 + 1) * this.res + x0 + 1];
    const a = h00 + (h10 - h00) * tx;
    const b = h01 + (h11 - h01) * tx;
    return a + (b - a) * tz;
  }

  excavate(wx: number, wz: number, radiusM: number, depthM: number): DigResult {
    const effR = Math.max(radiusM, this.spacingM * 1.15);
    const cellArea = this.spacingM * this.spacingM;
    const cx = Math.round((wx + this.sizeM * 0.5) / this.spacingM);
    const cz = Math.round((wz + this.sizeM * 0.5) / this.spacingM);
    const rc = Math.ceil(effR / this.spacingM) + 1;

    let vol = 0;
    let minH = Infinity;
    let exposedWater = false;
    let modified = false;
    const pos = this.geo.attributes.position as any;
    const col = this.geo.attributes.color as any;

    for (let dz = -rc; dz <= rc; dz++) {
      const gz = cz + dz;
      if (gz < 0 || gz >= this.res) continue;
      for (let dx = -rc; dx <= rc; dx++) {
        const gx = cx + dx;
        if (gx < 0 || gx >= this.res) continue;
        const px = -this.sizeM * 0.5 + gx * this.spacingM;
        const pz = -this.sizeM * 0.5 + gz * this.spacingM;
        const d = Math.hypot(px - wx, pz - wz);
        if (d > effR) continue;
        const f = 1.0 - d / effR;
        const delta = depthM * f * f;
        const idx = gz * this.res + gx;
        const oldH = this.heights[idx];
        const newH = Math.max(-2.5, oldH - delta);
        if (newH < oldH) {
          this.heights[idx] = newH;
          this.dugAttr[idx] = Math.min(1.0, (this.origHeights[idx] - newH) / 0.65);
          pos.setY(idx, newH);
          col.setX(idx, this.dugAttr[idx]);
          vol += (oldH - newH) * cellArea;
          modified = true;
        }
        minH = Math.min(minH, newH);
        if (newH < this.waterTableM) exposedWater = true;
      }
    }

    if (modified) {
      pos.needsUpdate = true;
      col.needsUpdate = true;
      this.geo.computeVertexNormals();
      this.totalExcavatedKg += vol * this.soilDensityKgM3;
    }

    return {
      modified,
      volumeM3: vol,
      massKg: vol * this.soilDensityKgM3,
      exposedWater,
      minHeightM: Number.isFinite(minH) ? minH : this.sampleHeight(wx, wz),
    };
  }

  getTotalExcavatedKg(): number {
    return this.totalExcavatedKg;
  }
}
