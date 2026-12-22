import {
  WebGPURenderer,
  AgXToneMapping,
  EquirectangularReflectionMapping,
  FogExp2,
  Scene,
  PerspectiveCamera,
  PCFShadowMap,
} from 'three/webgpu';
import { EXRLoader } from 'three/examples/jsm/loaders/EXRLoader.js';

export interface RendererContext {
  renderer: any;
  scene: any;
  camera: any;
  backendName: string;
  isSoftwareRenderer: boolean;
  dispose: () => void;
}

function detectSoftwareWebGL(): boolean {
  try {
    const c = document.createElement('canvas');
    const gl = c.getContext('webgl2') || c.getContext('webgl');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    if (!ext) return false;
    const str = String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) || '').toLowerCase();
    return /swiftshader|llvmpipe|software|mesa/.test(str);
  } catch {
    return true;
  }
}

export async function createWebGPUContext(container: HTMLElement): Promise<RendererContext> {
  const scene = new Scene();
  scene.fog = new FogExp2(0x4c5e4e, 0.0115);

  const camera = new PerspectiveCamera(52, window.innerWidth / window.innerHeight, 0.08, 600);
  camera.position.set(0.0, 3.2, 7.2);

  let renderer: any;
  let backendName = 'WebGPU';
  try {
    renderer = new WebGPURenderer({
      antialias: true,
      powerPreference: 'high-performance',
      forceWebGL: false,
    });
    await renderer.init();
    const isWebGPU = Boolean(renderer.backend?.isWebGPUBackend);
    backendName = isWebGPU ? 'WebGPU' : 'WebGL2';
  } catch {
    renderer = new WebGPURenderer({
      antialias: true,
      forceWebGL: true,
    });
    await renderer.init();
    backendName = 'WebGL2';
  }

  const isSoftwareRenderer = backendName !== 'WebGPU' && detectSoftwareWebGL();
  renderer.setPixelRatio(isSoftwareRenderer ? 1 : Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setClearColor(0x4c5e4e, 1);
  renderer.toneMapping = AgXToneMapping;
  renderer.toneMappingExposure = 0.88;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  container.appendChild(renderer.domElement);

  // Load real CC0 Poly Haven rainforest EXR HDRI as physical IBL & sky backdrop
  try {
    const exrLoader = new EXRLoader();
    const envTex = await exrLoader.loadAsync('/assets/hdri/rainforest_trail_1k.exr');
    envTex.mapping = EquirectangularReflectionMapping;
    scene.environment = envTex;
    scene.background = envTex;
    scene.backgroundIntensity = 0.62;
    scene.environmentIntensity = 0.72;
    scene.backgroundBlurriness = 0.05;
  } catch (err) {
    console.warn('HDRI load fallback:', err);
  }

  const onResize = () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  };
  window.addEventListener('resize', onResize);

  return {
    renderer,
    scene,
    camera,
    backendName,
    isSoftwareRenderer,
    dispose: () => {
      window.removeEventListener('resize', onResize);
      renderer.dispose?.();
    },
  };
}
