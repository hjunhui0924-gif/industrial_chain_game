import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

type Company = {
  company_id: string;
  name: string;
  tier: string;
  strategy: string;
  primary_product_id: string;
  market_share: string | number;
  order_backlog: string | number;
  capacity: string | number;
  status: "running" | "distressed" | "bankrupt";
  player_controlled?: boolean;
};

type Product = {
  product_id: string;
  name: string;
  quantity_unit?: string;
};

type Transaction = {
  seller_id: string;
  buyer_id: string;
  product_type: string;
  quantity: string | number;
  transaction_type?: string;
};

type GameState = {
  market?: {
    external_demand?: Record<string, string | number>;
    chip_demand?: string | number;
  };
  companies: Company[];
  transactions?: Transaction[];
};

type MapOptions = {
  selectedCompanyId?: string | null;
  companyEvents?: Record<string, { title?: string; description?: string }>;
  products?: Product[];
};

type WorldSlot = {
  x: number;
  z: number;
  tier: "upstream" | "midstream" | "downstream";
  zone: string;
  size: "small" | "medium" | "large";
};

type Vehicle = {
  root: THREE.Group;
  path: RoutePath;
  progress: number;
  speed: number;
  heading: number;
  direction: 1 | -1;
  baseScale: number;
};

type MovingDot = {
  mesh: THREE.Mesh;
  path: RoutePath;
  progress: number;
  speed: number;
};

type RoutePath = {
  points: THREE.Vector3[];
  cumulativeLengths: number[];
  totalLength: number;
};

type RouteEndpoint = {
  dock: THREE.Vector3;
  road: THREE.Vector3;
};

type RenderedRoute = {
  transaction: Transaction | null;
  sellerId: string;
  buyerId: string;
  path: RoutePath;
  active: boolean;
};

type Smoke = {
  mesh: THREE.Mesh;
  base: THREE.Vector3;
  phase: number;
};

type Ripple = {
  mesh: THREE.Mesh;
  phase: number;
};

const WORLD_LAYOUT: Record<string, WorldSlot> = {
  UPSTREAM_A: { x: -8, z: -5.2, tier: "upstream", zone: "硅片材料区", size: "medium" },
  UPSTREAM_B: { x: -8, z: 0, tier: "upstream", zone: "设备制造区", size: "large" },
  UPSTREAM_C: { x: -8, z: 5.2, tier: "upstream", zone: "特气与光刻胶区", size: "small" },
  MID_A: { x: 0, z: -5.2, tier: "midstream", zone: "先进晶圆主厂", size: "large" },
  MID_B: { x: 0, z: 0, tier: "midstream", zone: "特色工艺园区", size: "medium" },
  MID_C: { x: 0, z: 5.2, tier: "midstream", zone: "芯片设计中心", size: "medium" },
  DOWN_A: { x: 8, z: -5.2, tier: "downstream", zone: "先进封装区", size: "medium" },
  DOWN_B: { x: 8, z: 0, tier: "downstream", zone: "量产封测区", size: "small" },
  DOWN_C: { x: 8, z: 5.2, tier: "downstream", zone: "分销与模组区", size: "medium" },
};

const TIER_COLORS: Record<string, { main: number; dark: number; accent: number }> = {
  upstream: { main: 0x4f9a75, dark: 0x2f634c, accent: 0xa9d98b },
  midstream: { main: 0x4d86bb, dark: 0x294e78, accent: 0x9bc9ed },
  downstream: { main: 0xd38c3d, dark: 0x8d542a, accent: 0xf3c570 },
};

const MAP_ASSETS = {
  buildingA: "/models/building-a.glb",
  buildingB: "/models/building-b.glb",
  buildingC: "/models/building-c.glb",
  buildingD: "/models/building-d.glb",
  buildingE: "/models/building-e.glb",
  buildingF: "/models/building-f.glb",
  buildingG: "/models/building-g.glb",
  buildingH: "/models/building-h.glb",
  buildingI: "/models/building-i.glb",
  buildingJ: "/models/building-j.glb",
  buildingK: "/models/building-k.glb",
  buildingL: "/models/building-l.glb",
  buildingM: "/models/building-m.glb",
  buildingN: "/models/building-n.glb",
  buildingO: "/models/building-o.glb",
  buildingP: "/models/building-p.glb",
  buildingQ: "/models/building-q.glb",
  buildingR: "/models/building-r.glb",
  buildingS: "/models/building-s.glb",
  buildingT: "/models/building-t.glb",
} as const;

const COMPANY_BUILDINGS: Record<string, keyof typeof MAP_ASSETS> = {
  UPSTREAM_A: "buildingG",
  UPSTREAM_B: "buildingB",
  UPSTREAM_C: "buildingC",
  MID_A: "buildingA",
  MID_B: "buildingD",
  MID_C: "buildingH",
  DOWN_A: "buildingJ",
  DOWN_B: "buildingM",
  DOWN_C: "buildingQ",
};

const FALLBACK_ROUTES: Array<[string, string]> = [
  ["UPSTREAM_A", "MID_A"],
  ["UPSTREAM_B", "MID_B"],
  ["UPSTREAM_C", "MID_C"],
  ["MID_A", "DOWN_A"],
  ["MID_B", "DOWN_B"],
  ["MID_C", "DOWN_C"],
  ["DOWN_A", "EXTERNAL_MARKET"],
  ["DOWN_C", "EXTERNAL_MARKET"],
];

// Roads sit between building rows, like an actual isometric city grid. The
// wider row spacing gives every lot a visible frontage and keeps the 2.5D
// silhouettes from merging into one another on the foreground edge.
const ROAD_Z = [-8.05, -2.6, 2.6, 8.05];
const ROAD_X = [-4.2, 4.2, 12.2];

const COLORS = {
  sky: 0xbadce4,
  ground: 0x7eae62,
  groundLight: 0x9bcf76,
  road: 0x4a535b,
  sidewalk: 0xb9b69b,
  laneMark: 0xf4dda0,
  water: 0x69b8c8,
  waterLight: 0xa4e0dc,
  blue: 0x4ea1ff,
  teal: 0x35d0ba,
  amber: 0xf0b34d,
  red: 0xef6461,
  white: 0xffffff,
};

export function createThreeNetworkChart(element: HTMLElement, onClick?: (payload: { company: Company }) => void) {
  element.innerHTML = "";
  element.classList.add("three-map-host");

  const canvasLayer = document.createElement("div");
  canvasLayer.className = "three-map-canvas";
  const nameLabelLayer = document.createElement("div");
  nameLabelLayer.className = "map-name-label-layer";
  const accessibilityLayer = document.createElement("div");
  accessibilityLayer.className = "map-accessibility-layer";
  accessibilityLayer.setAttribute("aria-label", "产业链企业地图快捷入口");
  const emptyState = document.createElement("div");
  emptyState.className = "scene-empty three-map-empty";
  emptyState.textContent = "新建游戏或读取存档后，园区地图将在这里展开。";
  element.append(canvasLayer, nameLabelLayer, accessibilityLayer, emptyState);

  // 1.5x is a better quality/performance compromise for a continuously
  // animated orthographic map. DOM nameplates remain device-pixel sharp.
  const pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
  const renderer = new ThreeWorldRenderer(canvasLayer, nameLabelLayer, accessibilityLayer, onClick, pixelRatio);
  let latestState: GameState | null = null;
  let latestOptions: MapOptions = {};
  let destroyed = false;

  const setEmptyState = (visible: boolean) => {
    emptyState.classList.toggle("hidden", !visible);
    emptyState.setAttribute("aria-hidden", String(!visible));
  };

  const resize = () => renderer.resize(element.clientWidth, element.clientHeight);
  const resizeObserver = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(resize);
  resizeObserver?.observe(element);
  resize();

  const frame = () => {
    if (destroyed) return;
    renderer.tick();
    window.requestAnimationFrame(frame);
  };
  window.requestAnimationFrame(frame);

  return {
    render(state: GameState, options: MapOptions = {}) {
      latestState = state;
      latestOptions = options;
      setEmptyState(false);
      renderer.setState(state, options);
    },
    selectCompany(companyId: string | null) {
      renderer.selectCompany(companyId);
    },
    showEmptyState() {
      latestState = null;
      latestOptions = {};
      renderer.clearState();
      setEmptyState(true);
    },
    resize,
    destroy() {
      destroyed = true;
      resizeObserver?.disconnect();
      renderer.destroy();
      element.classList.remove("three-map-host");
    },
  };
}

class ThreeWorldRenderer {
  private readonly host: HTMLElement;
  private readonly nameLabelLayer: HTMLElement;
  private readonly a11yLayer: HTMLElement;
  private readonly onClick?: (payload: { company: Company }) => void;
  private readonly pixelRatio: number;
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene: THREE.Scene;
  private readonly camera: THREE.OrthographicCamera;
  private readonly world: THREE.Group;
  private readonly terrainGroup = new THREE.Group();
  private readonly routeGroup = new THREE.Group();
  private readonly companyGroup = new THREE.Group();
  private readonly trafficGroup = new THREE.Group();
  private readonly loader = new GLTFLoader();
  private readonly modelCache = new Map<string, THREE.Object3D>();
  private readonly raycaster = new THREE.Raycaster();
  private readonly pointer = new THREE.Vector2();
  private readonly companyHitMeshes: THREE.Mesh[] = [];
  private vehicles: Vehicle[] = [];
  private movingDots: MovingDot[] = [];
  private smoke: Smoke[] = [];
  private ripples: Ripple[] = [];
  private companyNodes = new Map<string, THREE.Group>();
  private state: GameState | null = null;
  private options: MapOptions = {};
  private width = 1000;
  private height = 700;
  private elapsed = 0;
  private destroyed = false;
  private accessibilityDirty = true;
  private renderInterval = 1 / 45;
  private lastRenderElapsed = -Infinity;
  private readonly reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

  constructor(host: HTMLElement, nameLabelLayer: HTMLElement, a11yLayer: HTMLElement, onClick: ((payload: { company: Company }) => void) | undefined, pixelRatio: number) {
    this.host = host;
    this.nameLabelLayer = nameLabelLayer;
    this.a11yLayer = a11yLayer;
    this.onClick = onClick;
    this.pixelRatio = pixelRatio;
    this.renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(pixelRatio);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.12;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    this.renderer.domElement.setAttribute("aria-label", "等距产业园区地图");
    this.renderer.domElement.style.display = "block";
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    host.appendChild(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(COLORS.sky);
    this.scene.fog = new THREE.Fog(COLORS.sky, 24, 48);
    this.camera = new THREE.OrthographicCamera(-12, 12, 8, -8, 0.1, 100);
    this.camera.position.set(15, 18, 15);
    this.camera.lookAt(0, 0, 0);
    this.world = new THREE.Group();
    this.world.add(this.terrainGroup, this.routeGroup, this.companyGroup, this.trafficGroup);
    // Traffic is a gameplay feedback layer. It must remain legible above the
    // large factory silhouettes while the roads and lots keep normal depth.
    this.trafficGroup.renderOrder = 50;
    this.scene.add(this.world);
    this.addLights();
    this.bindPointerEvents();
    void this.loadBuildingModels();
  }

  setState(state: GameState, options: MapOptions) {
    const sameState = this.state === state;
    const selectionChanged = this.options.selectedCompanyId !== options.selectedCompanyId;
    this.state = state;
    this.options = options;
    if (sameState) {
      if (selectionChanged) this.updateSelection();
      return;
    }
    this.draw();
  }

  selectCompany(companyId: string | null) {
    if (this.options.selectedCompanyId === companyId) return;
    this.options = { ...this.options, selectedCompanyId: companyId };
    this.updateSelection();
  }

  clearState() {
    this.state = null;
    this.options = {};
    this.clearGroups();
    this.nameLabelLayer.replaceChildren();
    this.a11yLayer.replaceChildren();
  }

  resize(width: number, height: number) {
    if (!width || !height) return;
    this.width = width;
    this.height = height;
    const aspect = width / height;
    const mobile = width < 620;
    this.renderInterval = mobile ? 1 / 30 : 1 / 45;
    // Leave enough vertical room for the model height and the foreground
    // water/terminal. The previous tight frustum clipped the bottom row and
    // made the world feel like a cropped diagram on narrow screens.
    const viewHeight = mobile ? 26.6 : 20.8;
    this.camera.left = (-viewHeight * aspect) / 2;
    this.camera.right = (viewHeight * aspect) / 2;
    this.camera.top = viewHeight / 2;
    this.camera.bottom = -viewHeight / 2;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
    this.renderer.shadowMap.needsUpdate = true;
    this.accessibilityDirty = true;
    this.syncAccessibilityLayer();
  }

  tick() {
    if (this.destroyed) return;
    if (this.reduceMotion) return;
    const delta = 1 / 60;
    this.elapsed += delta;
    this.vehicles.forEach((vehicle) => {
      vehicle.progress = (vehicle.progress + delta * vehicle.speed) % 1;
      const sample = sampleRoutePath(vehicle.path, easeInOut(vehicle.progress));
      vehicle.root.position.copy(sample.position);
      vehicle.root.rotation.y = sample.heading;
      vehicle.heading = sample.heading;
      vehicle.root.scale.set(vehicle.baseScale, vehicle.baseScale, vehicle.baseScale);
    });
    this.movingDots.forEach((dot) => {
      dot.progress = (dot.progress + delta * dot.speed) % 1;
      dot.mesh.position.copy(sampleRoutePath(dot.path, dot.progress).position);
    });
    this.smoke.forEach((item) => {
      const cycle = (this.elapsed * 0.42 + item.phase) % 1;
      item.mesh.position.set(item.base.x + Math.sin(this.elapsed * 1.7 + item.phase) * 0.18, item.base.y + cycle * 1.05, item.base.z);
      item.mesh.material = item.mesh.material as THREE.MeshStandardMaterial;
      (item.mesh.material as THREE.MeshStandardMaterial).opacity = (1 - cycle) * 0.28;
      item.mesh.scale.setScalar(0.72 + cycle * 0.7);
    });
    this.ripples.forEach((item) => {
      const cycle = (this.elapsed * 0.3 + item.phase) % 1;
      item.mesh.scale.set(0.75 + cycle * 1.5, 0.75 + cycle * 1.5, 0.75 + cycle * 1.5);
      (item.mesh.material as THREE.MeshBasicMaterial).opacity = (1 - cycle) * 0.3;
    });
    if (this.state && this.elapsed - this.lastRenderElapsed >= this.renderInterval) this.renderFrame();
  }

  destroy() {
    this.destroyed = true;
    this.clearGroups();
    this.nameLabelLayer.replaceChildren();
    this.a11yLayer.replaceChildren();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  private async loadBuildingModels() {
    const requiredKeys = new Set(Object.values(COMPANY_BUILDINGS));
    const entries = Object.entries(MAP_ASSETS).filter(([key]) => requiredKeys.has(key as keyof typeof MAP_ASSETS));
    await Promise.allSettled(entries.map(async ([key, url]) => {
      const gltf = await this.loader.loadAsync(url);
      this.modelCache.set(key, gltf.scene);
    }));
    this.renderer.domElement.dataset.modelCount = String(this.modelCache.size);
    if (!this.destroyed && this.state) this.draw();
  }

  private draw() {
    if (!this.state) return;
    this.renderer.shadowMap.needsUpdate = true;
    this.renderer.domElement.dataset.drawCount = String(Number(this.renderer.domElement.dataset.drawCount || "0") + 1);
    this.clearGroups();
    this.drawTerrain();
    this.drawRoutes();
    this.drawCompanies();
    this.drawRoadTraffic();
    this.renderFrame();
  }

  private clearGroups() {
    [this.terrainGroup, this.routeGroup, this.companyGroup, this.trafficGroup].forEach((group) => {
      while (group.children.length) {
        const child = group.children[group.children.length - 1];
        group.remove(child);
        disposeObjectTree(child);
      }
    });
    this.vehicles = [];
    this.movingDots = [];
    this.smoke = [];
    this.ripples = [];
    this.companyNodes.clear();
    this.companyHitMeshes.length = 0;
    this.nameLabelLayer.replaceChildren();
    this.accessibilityDirty = true;
  }

  private drawTerrain() {
    const ground = new THREE.Mesh(
      new THREE.BoxGeometry(30, 0.35, 22),
      new THREE.MeshStandardMaterial({ color: COLORS.ground, roughness: 1 }),
    );
    ground.position.y = -0.2;
    ground.receiveShadow = true;
    this.terrainGroup.add(ground);

    const meadow = new THREE.Mesh(
      new THREE.PlaneGeometry(28.8, 20.8),
      new THREE.MeshStandardMaterial({ color: COLORS.groundLight, roughness: 1, transparent: true, opacity: 0.72 }),
    );
    meadow.rotation.x = -Math.PI / 2;
    meadow.position.y = 0.01;
    meadow.receiveShadow = true;
    this.terrainGroup.add(meadow);

    this.addWater();
    this.drawRoadNetwork();
    this.addTrees();
    this.addRoadsideDetails();
    this.addMarketTerminal();
    this.addZoneSign("上游材料与设备园", -8, -9.15, TIER_COLORS.upstream.main);
    this.addZoneSign("中游晶圆制造园", 0, -9.15, TIER_COLORS.midstream.main);
    this.addZoneSign("下游封测与物流园", 8, -9.15, TIER_COLORS.downstream.main);
  }

  private drawRoadNetwork() {
    ROAD_Z.forEach((z, row) => {
      this.addRoad(0, z, 26, 1.15, row === 1 ? 0.16 : 0.11);
      for (let x = -12; x <= 12; x += 2.4) {
        this.addRoadMark(x, z, row === 1 ? COLORS.white : COLORS.laneMark);
      }
    });
    ROAD_X.forEach((x) => {
      this.addRoad(x, 0, 1.15, 17, 0.08);
      for (let z = -7.5; z <= 7.5; z += 2.4) this.addRoadMark(x, z, COLORS.laneMark, false);
    });
    ROAD_Z.forEach((z) => ROAD_X.forEach((x) => this.addIntersection(x, z)));
  }

  private addRoad(x: number, z: number, width: number, depth: number, opacity: number) {
    const road = new THREE.Mesh(
      new THREE.BoxGeometry(width, 0.13, depth),
      new THREE.MeshStandardMaterial({ color: COLORS.road, roughness: 0.92, transparent: true, opacity: 0.96 }),
    );
    road.position.set(x, 0.08, z);
    road.receiveShadow = true;
    this.terrainGroup.add(road);
    const sidewalk = new THREE.Mesh(
      new THREE.BoxGeometry(width + 0.22, 0.07, depth + 0.18),
      new THREE.MeshStandardMaterial({ color: COLORS.sidewalk, roughness: 1, transparent: true, opacity }),
    );
    sidewalk.position.set(x, 0.02, z);
    sidewalk.receiveShadow = true;
    this.terrainGroup.add(sidewalk);
  }

  private addRoadMark(x: number, z: number, color: number, horizontal = true) {
    const mark = new THREE.Mesh(
      new THREE.BoxGeometry(horizontal ? 0.7 : 0.1, 0.025, horizontal ? 0.07 : 0.7),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.74 }),
    );
    mark.position.set(x, 0.17, z);
    this.terrainGroup.add(mark);
  }

  private addIntersection(x: number, z: number) {
    const pad = new THREE.Mesh(
      new THREE.BoxGeometry(1.32, 0.12, 1.32),
      new THREE.MeshStandardMaterial({ color: 0x505b61, roughness: 0.92 }),
    );
    pad.position.set(x, 0.16, z);
    pad.receiveShadow = true;
    this.terrainGroup.add(pad);
  }

  private addWater() {
    const pond = new THREE.Mesh(
      new THREE.CircleGeometry(5.1, 12),
      new THREE.MeshStandardMaterial({ color: COLORS.water, roughness: 0.24, metalness: 0.05, transparent: true, opacity: 0.9 }),
    );
    pond.scale.set(1.25, 0.44, 1);
    pond.rotation.x = -Math.PI / 2;
    pond.position.set(2.3, 0.08, 8.7);
    pond.receiveShadow = true;
    this.terrainGroup.add(pond);
    for (let index = 0; index < 5; index += 1) {
      const ripple = new THREE.Mesh(
        new THREE.RingGeometry(0.35, 0.43, 24),
        new THREE.MeshBasicMaterial({ color: COLORS.waterLight, transparent: true, opacity: 0.26, side: THREE.DoubleSide }),
      );
      ripple.rotation.x = -Math.PI / 2;
      ripple.position.set(-0.3 + index * 1.35, 0.2, 8.35 + (index % 2) * 0.7);
      this.terrainGroup.add(ripple);
      this.ripples.push({ mesh: ripple, phase: index * 0.18 });
    }
  }

  private addMarketTerminal() {
    const terminal = new THREE.Group();
    terminal.position.set(11.1, 0, 8.55);

    const platform = new THREE.Mesh(
      new THREE.BoxGeometry(2.6, 0.16, 1.55),
      new THREE.MeshStandardMaterial({ color: 0xc88942, roughness: 0.9 }),
    );
    platform.position.y = 0.2;
    platform.castShadow = true;
    platform.receiveShadow = true;

    const warehouse = new THREE.Mesh(
      new THREE.BoxGeometry(1.25, 0.88, 1.1),
      new THREE.MeshStandardMaterial({ color: 0xe2a85a, roughness: 0.8 }),
    );
    warehouse.position.set(0.38, 0.72, 0.08);
    warehouse.castShadow = true;
    warehouse.receiveShadow = true;

    const roof = new THREE.Mesh(
      new THREE.BoxGeometry(1.58, 0.12, 1.36),
      new THREE.MeshStandardMaterial({ color: 0x8f4e2c, roughness: 0.86 }),
    );
    roof.position.set(0.38, 1.22, 0.08);
    roof.castShadow = true;

    const bay = new THREE.Mesh(
      new THREE.BoxGeometry(0.72, 0.52, 0.06),
      new THREE.MeshStandardMaterial({ color: 0x405666, roughness: 0.62 }),
    );
    bay.position.set(0.38, 0.6, -0.5);

    const canopy = new THREE.Mesh(
      new THREE.BoxGeometry(0.9, 0.08, 0.88),
      new THREE.MeshStandardMaterial({ color: COLORS.blue, roughness: 0.75 }),
    );
    canopy.position.set(-0.62, 1.18, -0.15);
    canopy.castShadow = true;

    const posts = [-0.95, -0.32].map((x) => {
      const post = new THREE.Mesh(
        new THREE.BoxGeometry(0.07, 0.95, 0.07),
        new THREE.MeshStandardMaterial({ color: 0xeff0d5, roughness: 0.8 }),
      );
      post.position.set(x, 0.7, -0.15);
      return post;
    });

    const cargo = [-0.95, -0.48].map((x, index) => {
      const crate = new THREE.Mesh(
        new THREE.BoxGeometry(0.34, 0.28 + index * 0.08, 0.34),
        new THREE.MeshStandardMaterial({ color: index ? 0x5e9cb4 : 0xe8c36b, roughness: 0.92 }),
      );
      crate.position.set(x, 0.42 + index * 0.04, 0.48);
      crate.castShadow = true;
      return crate;
    });

    terminal.add(platform, warehouse, roof, bay, canopy, ...posts, ...cargo);
    terminal.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (mesh.isMesh) mesh.receiveShadow = true;
    });
    this.terrainGroup.add(terminal);

    const sign = createLabelSprite("终端市场", "需求出口", COLORS.blue, 2.7, 0.62);
    sign.position.set(11.1, 2.02, 8.55);
    this.terrainGroup.add(sign);
  }

  private addTrees() {
    const positions = [
      [-13, -9.1, 1.15], [-12.6, 9.2, 0.9], [-2.8, -9.5, 0.8], [3.2, -9.45, 0.75],
      [13.3, -8.9, 1.05], [13.4, 6.9, 0.9], [-13.3, 2.5, 0.8], [13.2, 2.5, 0.75],
    ];
    positions.forEach(([x, z, scale], index) => {
      const tree = new THREE.Group();
      const trunk = new THREE.Mesh(
        new THREE.CylinderGeometry(0.12 * scale, 0.16 * scale, 0.85 * scale, 6),
        new THREE.MeshStandardMaterial({ color: 0x745238, roughness: 1 }),
      );
      trunk.position.y = 0.48 * scale;
      const crown = new THREE.Mesh(
        new THREE.ConeGeometry(0.62 * scale, 1.85 * scale, 7),
        new THREE.MeshStandardMaterial({ color: index % 2 ? 0x5e9f58 : 0x6fb862, roughness: 1 }),
      );
      crown.position.y = 1.55 * scale;
      tree.add(trunk, crown);
      tree.position.set(x, 0, z);
      tree.traverse((object) => {
        const mesh = object as THREE.Mesh;
        if (mesh.isMesh) {
          mesh.castShadow = true;
          mesh.receiveShadow = true;
        }
      });
      this.terrainGroup.add(tree);
    });
  }

  private addRoadsideDetails() {
    const lampPositions = [
      [-11.4, -8.05, 0.85], [-2.5, -8.05, 0.72], [6.4, -8.05, 0.78],
      [11.1, -2.6, 0.68], [-11.2, 2.6, 0.7], [6.5, 8.05, 0.76], [11.7, 5.0, 0.62],
    ];
    lampPositions.forEach(([x, z, scale]) => this.addStreetLamp(x, z, scale));

    const shrubPositions = [
      [-10.8, -4.0, 0.72], [-3.0, -7.0, 0.58], [3.0, -7.0, 0.62],
      [10.8, -4.1, 0.72], [-10.9, 6.5, 0.66], [3.1, 6.9, 0.6], [10.8, 6.7, 0.58],
      [-5.1, 7.0, 0.52],
    ];
    shrubPositions.forEach(([x, z, scale], index) => this.addShrub(x, z, scale, index));

    this.addContainerYard(3.15, -7.05);
    this.addContainerYard(-11.0, 0.9, 0.78);
  }

  private addStreetLamp(x: number, z: number, scale: number) {
    const lamp = new THREE.Group();
    const pole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.035 * scale, 0.06 * scale, 1.35 * scale, 6),
      new THREE.MeshStandardMaterial({ color: 0x536872, roughness: 0.85 }),
    );
    pole.position.y = 0.75 * scale;
    const arm = new THREE.Mesh(
      new THREE.BoxGeometry(0.35 * scale, 0.045 * scale, 0.045 * scale),
      new THREE.MeshStandardMaterial({ color: 0x536872, roughness: 0.85 }),
    );
    arm.position.set(0.14 * scale, 1.37 * scale, 0);
    const light = new THREE.Mesh(
      new THREE.SphereGeometry(0.1 * scale, 8, 6),
      new THREE.MeshStandardMaterial({ color: 0xffe4a4, emissive: 0xffbd57, emissiveIntensity: 0.7, roughness: 0.45 }),
    );
    light.position.set(0.3 * scale, 1.31 * scale, 0);
    lamp.add(pole, arm, light);
    lamp.position.set(x, 0.2, z);
    lamp.traverse((object) => {
      const mesh = object as THREE.Mesh;
      if (mesh.isMesh) mesh.castShadow = false;
    });
    this.terrainGroup.add(lamp);
  }

  private addShrub(x: number, z: number, scale: number, index: number) {
    const shrub = new THREE.Group();
    const shadow = new THREE.Mesh(
      new THREE.CircleGeometry(0.46 * scale, 12),
      new THREE.MeshBasicMaterial({ color: 0x426841, transparent: true, opacity: 0.18 }),
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = 0.03;
    const crown = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.42 * scale, 0),
      new THREE.MeshStandardMaterial({ color: index % 2 ? 0x5c9c50 : 0x77ae5b, roughness: 1, flatShading: true }),
    );
    crown.position.y = 0.4 * scale;
    crown.scale.y = 0.82;
    crown.castShadow = false;
    shrub.add(shadow, crown);
    shrub.position.set(x, 0.08, z);
    this.terrainGroup.add(shrub);
  }

  private addContainerYard(x: number, z: number, scale = 1) {
    const yard = new THREE.Group();
    const base = new THREE.Mesh(
      new THREE.BoxGeometry(1.35 * scale, 0.05, 0.72 * scale),
      new THREE.MeshStandardMaterial({ color: 0x9a825d, roughness: 0.96 }),
    );
    base.position.y = 0.22;
    const colors = [0x4c8e9d, 0xd07c49, 0xc7a55a];
    const crates = colors.map((color, index) => {
      const crate = new THREE.Mesh(
        new THREE.BoxGeometry(0.36 * scale, (0.24 + (index % 2) * 0.12) * scale, 0.34 * scale),
        new THREE.MeshStandardMaterial({ color, roughness: 0.9 }),
      );
      crate.position.set((-0.42 + index * 0.42) * scale, 0.39 * scale, index % 2 ? 0.08 : -0.08);
      crate.castShadow = false;
      return crate;
    });
    yard.add(base, ...crates);
    yard.position.set(x, 0, z);
    this.terrainGroup.add(yard);
  }

  private addZoneSign(text: string, x: number, z: number, color: number) {
    const sign = createLabelSprite(text, "产业网络", color, 3.4, 0.58);
    sign.position.set(x, 0.45, z);
    this.terrainGroup.add(sign);
  }

  private drawCompanies() {
    if (!this.state) return;
    this.state.companies.forEach((company) => {
      const slot = WORLD_LAYOUT[company.company_id];
      if (!slot) return;
      const isSelected = this.options.selectedCompanyId === company.company_id;
      const palette = TIER_COLORS[slot.tier];
      const sizeProfile = slot.size === "large"
        ? { lotWidth: 4.6, lotDepth: 3.8, modelWidth: 3.9, modelDepth: 3.35, modelHeight: 3.55 }
        : slot.size === "medium"
          ? { lotWidth: 4.3, lotDepth: 3.55, modelWidth: 3.65, modelDepth: 3.1, modelHeight: 3.18 }
          : { lotWidth: 4.02, lotDepth: 3.3, modelWidth: 3.35, modelDepth: 2.85, modelHeight: 2.85 };
      const root = new THREE.Group();
      root.position.set(slot.x, 0.18, slot.z);
      root.userData.company = company;
      root.userData.companyId = company.company_id;
      root.userData.selectionRadius = Math.max(sizeProfile.lotWidth, sizeProfile.lotDepth) * 0.43;
      this.companyNodes.set(company.company_id, root);

      const foundation = new THREE.Mesh(
        new THREE.BoxGeometry(sizeProfile.lotWidth + 0.18, 0.1, sizeProfile.lotDepth + 0.18),
        new THREE.MeshStandardMaterial({ color: palette.dark, roughness: 0.95 }),
      );
      foundation.position.y = 0.04;
      foundation.receiveShadow = true;

      const lot = new THREE.Mesh(
        new THREE.BoxGeometry(sizeProfile.lotWidth, 0.22, sizeProfile.lotDepth),
        new THREE.MeshStandardMaterial({ color: palette.main, roughness: 0.88, transparent: true, opacity: 0.92 }),
      );
      lot.position.y = 0.15;
      lot.receiveShadow = true;

      const roadZ = frontRoadZ(slot.z);
      const entryX = company.company_id.charCodeAt(company.company_id.length - 1) % 2 ? -1.05 : 1.05;
      const driveway = new THREE.Mesh(
        new THREE.BoxGeometry(0.78, 0.045, Math.abs(roadZ - slot.z) + 0.5),
        new THREE.MeshStandardMaterial({ color: COLORS.road, roughness: 0.95 }),
      );
      driveway.position.set(entryX, 0.29, (roadZ - slot.z) / 2);
      driveway.receiveShadow = true;

      const gate = new THREE.Mesh(
        new THREE.BoxGeometry(0.92, 0.12, 0.14),
        new THREE.MeshStandardMaterial({ color: COLORS.sidewalk, roughness: 0.88 }),
      );
      gate.position.set(entryX, 0.34, roadZ - slot.z - 0.18);
      gate.receiveShadow = true;

      root.add(foundation, lot, driveway, gate);
      this.addCompanyYard(root, palette, entryX);

      const modelKey = COMPANY_BUILDINGS[company.company_id];
      const cachedModel = modelKey ? this.modelCache.get(modelKey) : null;
      const model = cachedModel ? cachedModel.clone(true) : createFallbackBuilding(palette);
      model.userData.preserveResources = Boolean(cachedModel);
      fitModelToBounds(model, sizeProfile.modelHeight, sizeProfile.modelWidth, sizeProfile.modelDepth);
      model.position.y += 0.18;
      model.traverse((object) => {
        const mesh = object as THREE.Mesh;
        if (mesh.isMesh) {
          mesh.castShadow = true;
          mesh.receiveShadow = true;
        }
      });
      root.add(model);

      if (isSelected) {
        this.addSelectionRing(root);
      }

      const beaconColor = company.status === "bankrupt" ? COLORS.red : company.status === "distressed" ? COLORS.amber : COLORS.teal;
      const beacon = new THREE.Mesh(
        new THREE.SphereGeometry(0.16, 12, 8),
        new THREE.MeshStandardMaterial({ color: beaconColor, emissive: beaconColor, emissiveIntensity: 0.8 }),
      );
      beacon.position.set(1.45, sizeProfile.modelHeight + 0.05, 0.35);
      root.add(beacon);

      this.addSmoke(root, 0.55, sizeProfile.modelHeight + 0.1, company.company_id.length);
      if (company.player_controlled) root.add(createPlayerFlag());
      if (this.options.companyEvents?.[company.company_id]) {
        const eventMarker = createLabelSprite("!", "", COLORS.amber, 0.48, 0.48);
        eventMarker.position.set(-1.55, sizeProfile.modelHeight + 0.72, 0.1);
        root.add(eventMarker);
      }

      const hit = new THREE.Mesh(
        new THREE.BoxGeometry(sizeProfile.lotWidth, sizeProfile.modelHeight + 1.2, sizeProfile.lotDepth),
        new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }),
      );
      hit.position.y = (sizeProfile.modelHeight + 0.35) / 2;
      hit.userData.company = company;
      this.companyHitMeshes.push(hit);
      root.add(hit);
      this.companyGroup.add(root);
    });
    this.syncAccessibilityLayer();
  }

  private addSmoke(root: THREE.Group, x: number, y: number, seed: number) {
    for (let index = 0; index < 2; index += 1) {
      const puff = new THREE.Mesh(
        new THREE.SphereGeometry(0.2 + index * 0.08, 8, 6),
        new THREE.MeshStandardMaterial({ color: COLORS.white, transparent: true, opacity: 0.2, roughness: 1 }),
      );
      const base = new THREE.Vector3(x + index * 0.22, y + index * 0.16, 0);
      puff.position.copy(base);
      root.add(puff);
      this.smoke.push({ mesh: puff, base, phase: (seed * 0.13 + index * 0.31) % 1 });
    }
  }

  private addCompanyYard(root: THREE.Group, palette: { main: number; dark: number; accent: number }, entryX: number) {
    const yardX = entryX > 0 ? -1.42 : 1.42;
    const pallet = new THREE.Mesh(
      new THREE.BoxGeometry(0.72, 0.06, 0.42),
      new THREE.MeshStandardMaterial({ color: palette.dark, roughness: 0.95 }),
    );
    pallet.position.set(yardX, 0.34, 1.16);
    pallet.receiveShadow = true;
    const crates = [-0.2, 0.2].map((offset, index) => {
      const crate = new THREE.Mesh(
        new THREE.BoxGeometry(0.27, 0.24 + index * 0.08, 0.28),
        new THREE.MeshStandardMaterial({ color: index ? palette.accent : palette.main, roughness: 0.92 }),
      );
      crate.position.set(yardX + offset, 0.5 + index * 0.04, 1.16);
      crate.castShadow = true;
      return crate;
    });
    root.add(pallet, ...crates);
  }

  private addSelectionRing(root: THREE.Group) {
    const radius = Number(root.userData.selectionRadius || 1.8);
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(radius, radius + 0.12, 36),
      new THREE.MeshBasicMaterial({ color: COLORS.blue, transparent: true, opacity: 0.9, side: THREE.DoubleSide }),
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.33;
    ring.userData.selectionRing = true;
    root.userData.selectionRing = ring;
    root.add(ring);
  }

  private updateSelection() {
    this.companyNodes.forEach((root, companyId) => {
      const selected = companyId === this.options.selectedCompanyId;
      const currentRing = root.userData.selectionRing as THREE.Mesh | undefined;
      if (selected && !currentRing) {
        this.addSelectionRing(root);
      } else if (!selected && currentRing) {
        root.remove(currentRing);
        disposeObjectTree(currentRing);
        delete root.userData.selectionRing;
      }
    });
    this.updateRouteFocus();
    this.accessibilityDirty = true;
    this.renderFrame();
  }

  private routeIsFocused(sellerId: string, buyerId: string, active: boolean) {
    const focusId = this.options.selectedCompanyId;
    const hasTransactions = Boolean(active && this.state?.transactions?.length);
    return !hasTransactions || !focusId || sellerId === focusId || buyerId === focusId;
  }

  private updateRouteFocus() {
    const focusId = this.options.selectedCompanyId;
    const hasTransactions = Boolean(this.state?.transactions?.length);
    this.renderer.domElement.dataset.routeFocus = hasTransactions && focusId ? focusId : "all";
    this.routeGroup.traverse((object) => {
      const routeObject = object as THREE.Mesh | THREE.Line;
      const { routeSellerId, routeBuyerId, routeActive } = routeObject.userData;
      if (!routeSellerId && !routeBuyerId) return;
      const focused = !hasTransactions || !focusId || routeSellerId === focusId || routeBuyerId === focusId;
      const opacity = routeActive ? (focused ? 0.9 : 0.12) : (focused ? 0.32 : 0.08);
      const material = routeObject.material as THREE.Material & { opacity?: number; transparent?: boolean };
      if (material && "opacity" in material) material.opacity = opacity;
    });
    this.trafficGroup.traverse((object) => {
      if (!object.userData.routeActive) return;
      object.visible = this.routeIsFocused(object.userData.routeSellerId, object.userData.routeBuyerId, true);
    });
  }

  private drawRoutes() {
    if (!this.state) return;
    const active = (this.state.transactions || [])
      .slice(0, 12)
      .map((transaction, index) => ({ transaction, sellerId: transaction.seller_id, buyerId: transaction.buyer_id, path: this.routePathFor(transaction.seller_id, transaction.buyer_id, index) }))
      .filter((route): route is { transaction: Transaction; sellerId: string; buyerId: string; path: RoutePath } => Boolean(route.path));
    const routes: RenderedRoute[] = active.length
      ? active.map((route) => ({ ...route, active: true }))
      : FALLBACK_ROUTES.map(([sellerId, buyerId], index) => ({ transaction: null, sellerId, buyerId, path: this.routePathFor(sellerId, buyerId, index), active: false }))
          .filter((route): route is RenderedRoute => Boolean(route.path));
    const focusId = this.options.selectedCompanyId;
    const shouldFocus = Boolean(focusId && active.length);
    this.renderer.domElement.dataset.routeMode = active.length ? "transactions" : "network";
    this.renderer.domElement.dataset.routeFocus = shouldFocus ? focusId || "" : "all";

    routes.forEach((route, index) => {
      const focused = !shouldFocus || route.sellerId === focusId || route.buyerId === focusId;
      const color = route.active
        ? route.transaction?.transaction_type === "external" ? COLORS.blue : COLORS.teal
        : COLORS.laneMark;
      const opacity = route.active ? (focused ? 0.9 : 0.12) : (focused ? 0.32 : 0.08);
      const line = createRouteLine(route.path.points, color, opacity);
      line.userData.routeSellerId = route.sellerId;
      line.userData.routeBuyerId = route.buyerId;
      line.userData.routeActive = route.active;
      this.routeGroup.add(line);
      const dot = new THREE.Mesh(
        new THREE.SphereGeometry(route.active ? 0.15 : 0.11, 10, 8),
        new THREE.MeshBasicMaterial({ color, transparent: true, opacity: route.active ? (focused ? 0.98 : 0.18) : (focused ? 0.62 : 0.12) }),
      );
      dot.userData.routeSellerId = route.sellerId;
      dot.userData.routeBuyerId = route.buyerId;
      dot.userData.routeActive = route.active;
      dot.position.copy(route.path.points[0]);
      this.routeGroup.add(dot);
      this.movingDots.push({ mesh: dot, path: route.path, progress: index / Math.max(routes.length, 1), speed: route.active ? 0.2 : 0.11 });

      if (route.active) {
        this.addRouteVehicle(route.path, color, index, true, route.sellerId, route.buyerId);
      }
    });
  }

  private drawRoadTraffic() {
    const directions: string[] = [];
    const headings: string[] = [];
    ROAD_Z.forEach((z, row) => {
      const fromLeft = row !== 1;
      const start = new THREE.Vector3(fromLeft ? -11 : 11, 0.48, z + (row === 1 ? 0.18 : -0.18));
      const end = new THREE.Vector3(fromLeft ? 11 : -11, 0.48, start.z);
      directions.push(fromLeft ? "right" : "left");
      headings.push(vehicleHeading(start, end).toFixed(3));
      const color = row === 1 ? COLORS.blue : row === 2 ? COLORS.amber : COLORS.teal;
      this.addTrafficChevron(start, end, color, 0.34);
      this.addTrafficChevron(start, end, color, 0.72);
      this.addRouteVehicle(createRoutePath([start, end]), color, row + 10, false);
    });
    this.renderer.domElement.dataset.trafficDirections = directions.join(",");
    this.renderer.domElement.dataset.trafficHeadings = headings.join(",");
  }

  private addTrafficChevron(start: THREE.Vector3, end: THREE.Vector3, color: number, progress = 0.55) {
    const direction = end.clone().sub(start).normalize();
    const position = start.clone().lerp(end, progress);
    const arrow = new THREE.Mesh(
      new THREE.ConeGeometry(0.16, 0.48, 4),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.86, depthTest: false, depthWrite: false }),
    );
    arrow.position.copy(position);
    arrow.position.y = 0.56;
    arrow.rotation.y = Math.atan2(-direction.z, direction.x);
    arrow.rotation.z = -Math.PI / 2;
    arrow.renderOrder = 55;
    this.trafficGroup.add(arrow);
  }

  private addRouteVehicle(path: RoutePath, color: number, index: number, active: boolean, sellerId = "", buyerId = "") {
    const first = path.points[0];
    const last = path.points[path.points.length - 1];
    const direction: 1 | -1 = last.x >= first.x ? 1 : -1;
    const initialProgress = (index * 0.17) % 1;
    const initial = sampleRoutePath(path, initialProgress);
    const baseScale = active ? 0.78 : 0.9;
    const heading = initial.heading;
    const car = createVehicle(color, baseScale, direction, heading);
    car.userData.routeSellerId = sellerId;
    car.userData.routeBuyerId = buyerId;
    car.userData.routeActive = active;
    car.visible = this.routeIsFocused(sellerId, buyerId, active);
    car.position.copy(initial.position);
    this.trafficGroup.add(car);
    this.vehicles.push({ root: car, path, progress: initialProgress, speed: active ? 0.2 : 0.12 + (index % 3) * 0.015, heading, direction, baseScale });
  }

  private routePathFor(sellerId: string, buyerId: string, index: number) {
    const seller = this.routeEndpointFor(sellerId);
    const buyer = this.routeEndpointFor(buyerId);
    if (!seller || !buyer) return null;
    // Keep simultaneous transactions on slightly different lanes so the
    // public network remains legible when several companies trade at once.
    const laneOffset = ((index % 3) - 1) * 0.16;
    const sellerRoad = seller.road.clone();
    const buyerRoad = buyer.road.clone();
    sellerRoad.z += laneOffset;
    buyerRoad.z += laneOffset;
    const hubX = routeHubX(sellerRoad.x, buyerRoad.x);
    return createRoutePath([
      seller.dock,
      sellerRoad,
      new THREE.Vector3(hubX, 0.48, sellerRoad.z),
      new THREE.Vector3(hubX, 0.48, buyerRoad.z),
      buyerRoad,
      buyer.dock,
    ]);
  }

  private routeEndpointFor(companyId: string): RouteEndpoint | null {
    if (companyId === "EXTERNAL_MARKET") {
      const point = new THREE.Vector3(12.2, 0.48, ROAD_Z[ROAD_Z.length - 1]);
      return { dock: point.clone(), road: point };
    }
    const slot = WORLD_LAYOUT[companyId];
    if (!slot) return null;
    const roadZ = frontRoadZ(slot.z);
    return {
      dock: new THREE.Vector3(slot.x, 0.48, slot.z + Math.sign(roadZ - slot.z) * 1.62),
      road: new THREE.Vector3(slot.x, 0.48, roadZ),
    };
  }

  private addLights() {
    this.scene.add(new THREE.HemisphereLight(0xe8f6ef, 0x456247, 2.2));
    const sun = new THREE.DirectionalLight(0xfff3cf, 3.5);
    sun.position.set(-10, 20, 12);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.camera.left = -18;
    sun.shadow.camera.right = 18;
    sun.shadow.camera.top = 18;
    sun.shadow.camera.bottom = -18;
    this.scene.add(sun);
    const fill = new THREE.DirectionalLight(0x9bd8e8, 1.2);
    fill.position.set(14, 9, -10);
    this.scene.add(fill);
  }

  private bindPointerEvents() {
    this.renderer.domElement.addEventListener("pointerup", (event) => {
      const rect = this.renderer.domElement.getBoundingClientRect();
      this.pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      this.pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      this.raycaster.setFromCamera(this.pointer, this.camera);
      const hit = this.raycaster.intersectObjects(this.companyHitMeshes, false)[0];
      const company = hit?.object.userData.company as Company | undefined;
      if (company) this.onClick?.({ company });
    });
    this.renderer.domElement.addEventListener("wheel", (event) => {
      event.preventDefault();
      this.camera.zoom = clamp(this.camera.zoom - event.deltaY * 0.001, 0.82, 1.28);
      this.camera.updateProjectionMatrix();
      this.accessibilityDirty = true;
      this.syncAccessibilityLayer();
      this.renderFrame();
    }, { passive: false });
  }

  private syncAccessibilityLayer() {
    if (!this.state || !this.accessibilityDirty) return;
    this.nameLabelLayer.replaceChildren();
    this.a11yLayer.replaceChildren();
    const rect = this.renderer.domElement.getBoundingClientRect();
    // draw() builds the scene immediately before the first render. Three.js
    // has not necessarily propagated the new group/camera transforms to
    // matrixWorld yet, so update both before projecting DOM labels and hit
    // areas. Without this, all slots can project as if they were at z=0.
    this.camera.updateMatrixWorld(true);
    this.world.updateMatrixWorld(true);
    this.state.companies.forEach((company) => {
      const root = this.companyNodes.get(company.company_id);
      if (!root || !rect.width || !rect.height) return;
      const worldPosition = new THREE.Vector3();
      root.getWorldPosition(worldPosition);
      worldPosition.y += 1.7;
      worldPosition.project(this.camera);
      const scale = this.width < 620 ? 0.72 : 0.92;
      // Keep company names in screen space. The map can be zoomed out to fit
      // nine lots on a phone, but the nameplate should stay crisp and readable
      // instead of shrinking with a CanvasTexture.
      const nameLabel = document.createElement("div");
      nameLabel.className = `map-nameplate map-nameplate-${WORLD_LAYOUT[company.company_id]?.tier || "midstream"}`;
      if (company.player_controlled) nameLabel.classList.add("player");
      nameLabel.textContent = company.name;
      nameLabel.setAttribute("aria-hidden", "true");
      const namePosition = new THREE.Vector3();
      root.getWorldPosition(namePosition);
      namePosition.y += 3.45;
      namePosition.project(this.camera);
      const projectedNameX = (namePosition.x + 1) * rect.width * 0.5;
      const projectedNameY = (1 - namePosition.y) * rect.height * 0.5;
      const nameMargin = this.width < 620 ? 60 : 68;
      nameLabel.style.left = `${clamp(projectedNameX, nameMargin, rect.width - nameMargin)}px`;
      nameLabel.style.top = `${clamp(projectedNameY, 20, rect.height - 20)}px`;
      this.nameLabelLayer.appendChild(nameLabel);

      const button = document.createElement("button");
      button.type = "button";
      button.className = "map-accessible-hit";
      button.setAttribute("aria-label", `${company.name}，${company.status === "bankrupt" ? "已破产" : company.status === "distressed" ? "经营预警" : "运行中"}`);
      button.style.left = `${(worldPosition.x + 1) * rect.width * 0.5 - 54 * scale}px`;
      button.style.top = `${(1 - worldPosition.y) * rect.height * 0.5 - 45 * scale}px`;
      button.style.width = `${108 * scale}px`;
      button.style.height = `${90 * scale}px`;
      button.addEventListener("click", () => this.onClick?.({ company }));
      this.a11yLayer.appendChild(button);
    });
    this.accessibilityDirty = false;
  }

  private renderFrame() {
    this.renderer.render(this.scene, this.camera);
    this.renderer.domElement.dataset.renderCount = String(Number(this.renderer.domElement.dataset.renderCount || "0") + 1);
    this.lastRenderElapsed = this.elapsed;
    this.syncAccessibilityLayer();
  }
}

function disposeObjectTree(object: THREE.Object3D, preserveResources = false, visited = new Set<THREE.Object3D>()) {
  if (visited.has(object)) return;
  visited.add(object);
  const preserve = preserveResources || Boolean(object.userData.preserveResources);
  if (!preserve) {
    const mesh = object as THREE.Mesh;
    if (mesh.geometry) mesh.geometry.dispose();
    const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
    if (material) {
      const materials = Array.isArray(material) ? material : [material];
      materials.forEach((item) => {
        const textureMaterial = item as THREE.Material & { map?: THREE.Texture | null; alphaMap?: THREE.Texture | null };
        textureMaterial.map?.dispose();
        textureMaterial.alphaMap?.dispose();
        item.dispose();
      });
    }
  }
  object.children.forEach((child) => disposeObjectTree(child, preserve, visited));
}

function createRouteLine(points: THREE.Vector3[], color: number, opacity: number) {
  const geometry = new THREE.BufferGeometry().setFromPoints(points);
  const material = new THREE.LineDashedMaterial({ color, dashSize: 0.46, gapSize: 0.28, linewidth: 1, transparent: true, opacity });
  const line = new THREE.Line(geometry, material);
  line.computeLineDistances();
  return line;
}

function createVehicle(color: number, scale: number, direction: 1 | -1, heading: number) {
  // The model is authored facing +X. Heading is calculated from the actual
  // route vector; a right-to-left route therefore rotates the car by PI and
  // puts the cab/headlamps on the left without an extra mirror.
  const root = new THREE.Group();
  root.scale.setScalar(scale);
  root.rotation.y = heading;
  root.userData.travelDirection = direction === 1 ? "right" : "left";
  root.renderOrder = 52;
  const bodyMaterial = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.08, roughness: 0.72 });
  const darkMaterial = new THREE.MeshStandardMaterial({ color: 0x26343b, roughness: 0.68 });
  const glassMaterial = new THREE.MeshStandardMaterial({ color: 0x9edce2, roughness: 0.2, metalness: 0.1 });
  const headlightMaterial = new THREE.MeshStandardMaterial({ color: 0xfff1a4, emissive: 0xffd45c, emissiveIntensity: 1.3 });
  const tailLightMaterial = new THREE.MeshStandardMaterial({ color: 0xef6461, emissive: 0x9b252d, emissiveIntensity: 0.8 });
  const shadow = new THREE.Mesh(new THREE.CircleGeometry(0.64, 16), new THREE.MeshBasicMaterial({ color: 0x233b35, transparent: true, opacity: 0.24 }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = 0.02;
  const chassis = new THREE.Mesh(new THREE.BoxGeometry(1.45, 0.36, 0.72), darkMaterial);
  chassis.position.y = 0.48;
  const cargo = new THREE.Mesh(new THREE.BoxGeometry(0.88, 0.48, 0.68), bodyMaterial);
  cargo.position.set(-0.2, 0.73, 0);
  const cargoStripe = new THREE.Mesh(new THREE.BoxGeometry(0.74, 0.065, 0.7), new THREE.MeshStandardMaterial({ color: 0xffe5a3, roughness: 0.72, depthTest: false, depthWrite: false }));
  cargoStripe.position.set(-0.2, 0.9, 0);
  const cab = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.48, 0.7), bodyMaterial);
  cab.position.set(0.55, 0.72, 0);
  const cabRoof = new THREE.Mesh(new THREE.BoxGeometry(0.62, 0.08, 0.74), darkMaterial);
  cabRoof.position.set(0.55, 0.99, 0);
  const windscreen = new THREE.Mesh(new THREE.BoxGeometry(0.025, 0.25, 0.54), glassMaterial);
  windscreen.position.set(0.84, 0.78, 0);
  const nose = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.27, 0.65), bodyMaterial);
  nose.position.set(0.84, 0.54, 0);
  const rearPanel = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.3, 0.64), darkMaterial);
  rearPanel.position.set(-0.94, 0.6, 0);
  const frontLights = [-0.24, 0.24].map((z) => {
    const light = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.1, 0.12), headlightMaterial);
    light.position.set(0.96, 0.59, z);
    return light;
  });
  const rearLights = [-0.24, 0.24].map((z) => {
    const light = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.1, 0.12), tailLightMaterial);
    light.position.set(-0.94, 0.57, z);
    return light;
  });
  const arrow = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.36, 4), headlightMaterial);
  arrow.rotation.z = -Math.PI / 2;
  arrow.position.set(1.12, 0.76, 0);
  const roofArrowShape = new THREE.Shape();
  roofArrowShape.moveTo(-0.22, -0.14);
  roofArrowShape.lineTo(0.2, 0);
  roofArrowShape.lineTo(-0.22, 0.14);
  roofArrowShape.closePath();
  const roofArrow = new THREE.Mesh(
    new THREE.ShapeGeometry(roofArrowShape),
    new THREE.MeshBasicMaterial({ color: 0xffe48b, side: THREE.DoubleSide }),
  );
  roofArrow.rotation.x = -Math.PI / 2;
  roofArrow.position.set(0.42, 1.06, 0);
  const wheelMaterial = new THREE.MeshStandardMaterial({ color: 0x1d2930, roughness: 0.92 });
  const wheels = [-0.55, 0.55].flatMap((x) => [-0.37, 0.37].map((z) => {
    const wheel = new THREE.Mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.11, 10), wheelMaterial);
    wheel.rotation.x = Math.PI / 2;
    wheel.position.set(x, 0.3, z);
    return wheel;
  }));
  root.add(shadow, chassis, cargo, cargoStripe, cab, cabRoof, windscreen, nose, rearPanel, roofArrow, arrow, ...wheels, ...frontLights, ...rearLights);
  root.traverse((object) => {
    const mesh = object as THREE.Mesh;
    if (mesh.isMesh) {
      mesh.castShadow = false;
      mesh.renderOrder = 52;
    }
  });
  return root;
}

function createFallbackBuilding(palette: { main: number; dark: number; accent: number }) {
  const group = new THREE.Group();
  const body = new THREE.Mesh(new THREE.BoxGeometry(2.7, 1.8, 2.2), new THREE.MeshStandardMaterial({ color: palette.main }));
  body.position.y = 0.9;
  const roof = new THREE.Mesh(new THREE.ConeGeometry(1.9, 1.2, 4), new THREE.MeshStandardMaterial({ color: palette.accent }));
  roof.rotation.y = Math.PI / 4;
  roof.position.y = 2.3;
  const chimney = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.25, 1.1, 6), new THREE.MeshStandardMaterial({ color: palette.dark }));
  chimney.position.set(0.7, 2.8, 0.2);
  group.add(body, roof, chimney);
  return group;
}

function fitModelToBounds(model: THREE.Object3D, height: number, maxWidth: number, maxDepth: number) {
  const box = new THREE.Box3().setFromObject(model);
  const size = new THREE.Vector3();
  box.getSize(size);
  const scale = Math.min(
    size.y > 0 ? height / size.y : 1,
    size.x > 0 ? maxWidth / size.x : 1,
    size.z > 0 ? maxDepth / size.z : 1,
  );
  model.scale.setScalar(scale);
  const fitted = new THREE.Box3().setFromObject(model);
  const center = new THREE.Vector3();
  fitted.getCenter(center);
  model.position.x -= center.x;
  model.position.z -= center.z;
  model.position.y -= fitted.min.y;
}

function createLabelSprite(title: string, subtitle: string, color: number, width: number, height: number) {
  const canvas = document.createElement("canvas");
  const compactLabel = !subtitle;
  canvas.width = compactLabel ? 640 : 768;
  canvas.height = compactLabel ? 128 : 160;
  const context = canvas.getContext("2d");
  if (!context) return new THREE.Sprite();
  context.clearRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = `#${color.toString(16).padStart(6, "0")}`;
  roundRect(context, 8, 8, canvas.width - 16, canvas.height - 16, compactLabel ? 22 : 26);
  context.fill();
  context.strokeStyle = "rgba(255,255,255,.4)";
  context.lineWidth = 3;
  context.stroke();
  context.fillStyle = "#fff7d7";
  context.shadowColor = "rgba(10, 22, 30, .42)";
  context.shadowBlur = 7;
  context.font = compactLabel ? "700 42px Segoe UI, Microsoft YaHei, sans-serif" : "700 38px Segoe UI, Microsoft YaHei, sans-serif";
  context.fillText(title, 32, compactLabel ? 78 : 64);
  context.shadowColor = "transparent";
  context.shadowBlur = 0;
  if (!compactLabel) {
    context.fillStyle = "rgba(255,247,215,.76)";
    context.font = "500 19px Segoe UI, Microsoft YaHei, sans-serif";
    context.fillText(subtitle, 32, 104, canvas.width - 64);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.minFilter = THREE.LinearFilter;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false }));
  sprite.scale.set(width, height, 1);
  sprite.renderOrder = 20;
  return sprite;
}

function roundRect(context: CanvasRenderingContext2D, x: number, y: number, width: number, height: number, radius: number) {
  context.beginPath();
  context.moveTo(x + radius, y);
  context.arcTo(x + width, y, x + width, y + height, radius);
  context.arcTo(x + width, y + height, x, y + height, radius);
  context.arcTo(x, y + height, x, y, radius);
  context.arcTo(x, y, x + width, y, radius);
  context.closePath();
}

function createPlayerFlag() {
  const flag = new THREE.Group();
  const pole = new THREE.Mesh(
    new THREE.CylinderGeometry(0.035, 0.05, 0.95, 6),
    new THREE.MeshStandardMaterial({ color: 0xf2e5b2, roughness: 0.8, depthTest: false, depthWrite: false }),
  );
  pole.position.set(-1.35, 1.35, 0.25);
  const pennant = new THREE.Mesh(
    new THREE.BoxGeometry(0.58, 0.3, 0.045),
    new THREE.MeshStandardMaterial({ color: COLORS.blue, emissive: 0x194b8f, emissiveIntensity: 0.18, depthTest: false, depthWrite: false }),
  );
  pennant.position.set(-1.08, 1.68, 0.25);
  flag.add(pole, pennant);
  flag.renderOrder = 21;
  return flag;
}

function createRoutePath(points: THREE.Vector3[]): RoutePath {
  const cleanPoints = points.filter((point, index) => index === 0 || point.distanceToSquared(points[index - 1]) > 0.0001);
  const cumulativeLengths = [0];
  let totalLength = 0;
  for (let index = 1; index < cleanPoints.length; index += 1) {
    totalLength += cleanPoints[index - 1].distanceTo(cleanPoints[index]);
    cumulativeLengths.push(totalLength);
  }
  return { points: cleanPoints, cumulativeLengths, totalLength };
}

function sampleRoutePath(path: RoutePath, progress: number) {
  if (path.points.length < 2 || path.totalLength <= 0) {
    return { position: path.points[0]?.clone() || new THREE.Vector3(), heading: 0 };
  }
  const distance = clamp(progress, 0, 1) * path.totalLength;
  let segment = 1;
  while (segment < path.cumulativeLengths.length - 1 && path.cumulativeLengths[segment] < distance) segment += 1;
  const startDistance = path.cumulativeLengths[segment - 1];
  const endDistance = path.cumulativeLengths[segment];
  const segmentProgress = endDistance === startDistance ? 0 : (distance - startDistance) / (endDistance - startDistance);
  const start = path.points[segment - 1];
  const end = path.points[segment];
  return {
    position: start.clone().lerp(end, segmentProgress),
    heading: vehicleHeading(start, end),
  };
}

function routeHubX(startX: number, endX: number) {
  const minimum = Math.min(startX, endX);
  const maximum = Math.max(startX, endX);
  const between = ROAD_X.filter((x) => x >= minimum && x <= maximum);
  const candidates = between.length ? between : ROAD_X;
  const midpoint = (startX + endX) / 2;
  return candidates.reduce((closest, x) => Math.abs(x - midpoint) < Math.abs(closest - midpoint) ? x : closest, candidates[0]);
}

function frontRoadZ(z: number) {
  return ROAD_Z.find((roadZ) => roadZ > z) || ROAD_Z[ROAD_Z.length - 1];
}

function vehicleHeading(start: THREE.Vector3, end: THREE.Vector3) {
  return Math.atan2(-(end.z - start.z), end.x - start.x);
}

function easeInOut(value: number) {
  return value < 0.5 ? 2 * value * value : 1 - Math.pow(-2 * value + 2, 2) / 2;
}

function clamp(value: number, minimum: number, maximum: number) {
  return Math.max(minimum, Math.min(value, maximum));
}
