import {
  Mesh,
  MeshStandardNodeMaterial,
  PlaneGeometry,
  RepeatWrapping,
  TextureLoader,
} from 'three/webgpu';
import { color, float, mix, time, texture, uv, vec2, sin, cos, uniform } from 'three/tsl';

export class PeatWaterSurface {
  mesh: any;
  uRainIntensity = uniform(0.0);

  async init(scene: any, sizeM: number, waterTableM: number): Promise<void> {
    const loader = new TextureLoader();
    const loadNrm = async (path: string) => {
      const t: any = await loader.loadAsync(path);
      t.wrapS = RepeatWrapping;
      t.wrapT = RepeatWrapping;
      t.anisotropy = 4;
      return t;
    };
    const [na, nb] = await Promise.all([
      loadNrm('/assets/textures/water_normal_a.png'),
      loadNrm('/assets/textures/water_normal_b.png'),
    ]);
    na.repeat.set(sizeM / 6.5, sizeM / 6.5);
    nb.repeat.set(sizeM / 4.2, sizeM / 4.2);
    void nb;

    const geo = new PlaneGeometry(sizeM * 1.15, sizeM * 1.15, 64, 64);
    geo.rotateX(-Math.PI / 2);

    const mat = new MeshStandardNodeMaterial();
    const wuv1 = uv().mul(vec2(sizeM / 6.5, sizeM / 6.5)).add(vec2(time.mul(0.018), time.mul(0.011)));
    const wuv2 = uv().mul(vec2(sizeM / 4.2, sizeM / 4.2)).add(vec2(time.mul(-0.014), time.mul(0.021)));
    const rA = texture(na, wuv1).rg;
    const rB = texture(na, wuv2).rg;
    const ripple = rA.x.add(rB.y).mul(0.5);

    // Authentic Borneo peat tannin tea-amber tint with crisp sky/canopy Fresnel reflections
    const deepTannin = color(0x140b03);
    const shallowAmber = color(0x3f240b);
    const waveMod = sin(uv().x.mul(180.0).add(time.mul(1.8))).mul(cos(uv().y.mul(160.0).sub(time.mul(1.4)))).mul(0.5).add(0.5);
    mat.colorNode = mix(deepTannin, shallowAmber, ripple.mul(0.55).add(waveMod.mul(0.18)));
    mat.roughnessNode = mix(float(0.02), float(0.10), this.uRainIntensity.mul(0.04));
    mat.metalnessNode = float(0.12);
    mat.transparent = true;
    mat.opacity = 0.88;
    mat.normalMap = na;
    mat.normalScale.set(0.32, 0.32);

    this.mesh = new Mesh(geo, mat);
    this.mesh.position.y = waterTableM;
    this.mesh.name = 'BorneoPeatWater';
    scene.add(this.mesh);
  }

  setRainIntensity(mmHr: number): void {
    this.uRainIntensity.value = Math.min(20.0, Math.max(0.0, mmHr));
  }
}
