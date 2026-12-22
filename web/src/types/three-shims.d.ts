declare module 'three/webgpu' {
  export const WebGPURenderer: any;
  export const MeshStandardNodeMaterial: any;
  export const MeshBasicNodeMaterial: any;
  export const AgXToneMapping: number;
  export const EquirectangularReflectionMapping: number;
  export const SRGBColorSpace: string;
  export const RepeatWrapping: number;
  export const LinearFilter: number;
  export const LinearMipmapLinearFilter: number;
  export const DoubleSide: number;
  export const PCFSoftShadowMap: number;
  export const PCFShadowMap: number;
  export const ACESFilmicToneMapping: number;
  export const AnimationMixer: any;
  export const Box3: any;
  export const BoxGeometry: any;
  export const BufferAttribute: any;
  export const BufferGeometry: any;
  export const Color: any;
  export const CylinderGeometry: any;
  export const DirectionalLight: any;
  export const FogExp2: any;
  export const Group: any;
  export const HemisphereLight: any;
  export const InstancedMesh: any;
  export const Line: any;
  export const LineBasicMaterial: any;
  export const LineSegments: any;
  export const LoopOnce: any;
  export const Matrix4: any;
  export const Mesh: any;
  export const MeshBasicMaterial: any;
  export const MeshStandardMaterial: any;
  export const PerspectiveCamera: any;
  export const PlaneGeometry: any;
  export const Quaternion: any;
  export const Scene: any;
  export const SphereGeometry: any;
  export const TextureLoader: any;
  export const Vector3: any;
}

declare module 'three/tsl' {
  export const uniform: any;
  export const time: any;
  export const uv: any;
  export const texture: any;
  export const positionLocal: any;
  export const positionWorld: any;
  export const normalWorld: any;
  export const attribute: any;
  export const color: any;
  export const float: any;
  export const vec2: any;
  export const vec3: any;
  export const vec4: any;
  export const mix: any;
  export const sin: any;
  export const cos: any;
  export const abs: any;
  export const clamp: any;
  export const smoothstep: any;
  export const normalize: any;
  export const dot: any;
  export const pow: any;
  export const max: any;
  export const min: any;
  export const cameraPosition: any;
  export const modelWorldMatrix: any;
  export const length: any;
}

declare module 'three/examples/jsm/loaders/GLTFLoader.js' {
  export class GLTFLoader {
    loadAsync(url: string): Promise<any>;
  }
}

declare module 'three/examples/jsm/loaders/EXRLoader.js' {
  export class EXRLoader {
    loadAsync(url: string): Promise<any>;
  }
}

declare module 'three/examples/jsm/controls/OrbitControls.js' {
  export class OrbitControls {
    target: any;
    enableDamping: boolean;
    dampingFactor: number;
    maxPolarAngle: number;
    minDistance: number;
    maxDistance: number;
    constructor(camera: any, domElement: HTMLElement);
    update(): void;
    dispose(): void;
  }
}

declare module 'suncalc' {
  export function getPosition(date: Date, lat: number, lon: number): { altitude: number; azimuth: number };
}
