// The first screen's fan of glass cards, each holding a real picture of this app.
// index.html loads this file after the text, and only when the visitor's browser can show it.
import {AdditiveBlending, BackSide, BoxGeometry, BufferGeometry, Color, ExtrudeGeometry, FrontSide, Float32BufferAttribute, Group, LineBasicMaterial, LineLoop, LinearMipmapLinearFilter, Mesh,
  MeshBasicMaterial, MeshPhysicalMaterial, NoToneMapping, PMREMGenerator, PerspectiveCamera, SRGBColorSpace, Scene, Shape, ShapeGeometry, TextureLoader, WebGLRenderer} from 'three';

const PICTURES = ['how', 'evidence', 'live', 'corridor', 'scenarios'];   // left to right; the middle card is in front
const W = 3, H = 4, RADIUS = 0.2, DEPTH = 0.15, BEVEL = 0.035, FRAME = 0.09;
const REACH = 5.6, STEP = 0.175;                                         // how far below the cards the fan turns, and the angle between cards
const OPEN_MS = 1100;

const css = getComputedStyle(document.documentElement), token = n => new Color(css.getPropertyValue(n).trim());
const PAPER = token('--color-background-body'), LINE = token('--color-border');

function rounded(w, h, r) {
  const s = new Shape(), x = w / 2, y = h / 2;
  s.moveTo(-x + r, -y); s.lineTo(x - r, -y); s.absarc(x - r, -y + r, r, -Math.PI / 2, 0);
  s.lineTo(x, y - r); s.absarc(x - r, y - r, r, 0, Math.PI / 2);
  s.lineTo(-x + r, y); s.absarc(-x + r, y - r, r, Math.PI / 2, Math.PI);
  s.lineTo(-x, -y + r); s.absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5);
  return s;
}

// A small neutral studio: two soft boxes and a strip light, seen only as reflections in the glass
function studio(renderer) {
  const room = new Scene(), box = new BoxGeometry();
  const add = (colour, power, size, at, side = FrontSide, roll = 0) => {
    const m = new Mesh(box, new MeshBasicMaterial({color: colour.clone().multiplyScalar(power), side})); m.scale.set(...size); m.position.set(...at); m.lookAt(0, 0, 0); m.rotateZ(roll); room.add(m);
  };
  const white = new Color(1, 1, 1);
  add(PAPER, 0.92, [30, 30, 30], [0, 0, 0.001], BackSide);
  add(white, 9, [7, 3, 0.1], [-5, 8, 7]); add(white, 4, [5, 5, 0.1], [9, 2, 5]); add(white, 12, [0.8, 12, 0.1], [-10, 1, 3]);
  add(white, 5, [1.5, 14, 0.1], [-6.4, 1.6, 7.6], FrontSide, -0.5);       // the slanted sheen across the front card
  const pmrem = new PMREMGenerator(renderer), map = pmrem.fromScene(room, 0.03).texture; pmrem.dispose();
  return map;
}

export async function start(canvas, {still = false, onLost} = {}) {
  const renderer = new WebGLRenderer({canvas, alpha: true, antialias: true, powerPreference: 'default', preserveDrawingBuffer: still});
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  renderer.toneMapping = NoToneMapping;                                  // the pictures keep their exact colours
  const scene = new Scene(), camera = new PerspectiveCamera(26, 1, 0.1, 60), fan = new Group();
  scene.environment = studio(renderer); scene.add(fan);

  const loader = new TextureLoader(), sharp = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  const maps = await Promise.all(PICTURES.map(n => loader.loadAsync(n + '.webp')));
  const slab = new ExtrudeGeometry(rounded(W - BEVEL * 2, H - BEVEL * 2, RADIUS), {depth: DEPTH, bevelEnabled: true, bevelThickness: BEVEL, bevelSize: BEVEL, bevelSegments: 4, curveSegments: 10});
  const face = new ShapeGeometry(rounded(W - FRAME * 2, H - FRAME * 2, RADIUS - 0.04), 10);
  const p = face.attributes.position, uv = face.attributes.uv;
  for (let i = 0; i < p.count; i++) uv.setXY(i, p.getX(i) / (W - FRAME * 2) + 0.5, p.getY(i) / (H - FRAME * 2) + 0.5);
  const glass = new MeshPhysicalMaterial({color: 0xffffff, roughness: 0, transmission: 1, thickness: 0.12, ior: 1.48, clearcoat: 1, clearcoatRoughness: 0.08, specularIntensity: 0.5});
  // The picture sits at the front of the glass so its words stay sharp; this adds only the reflections over it
  const gloss = new MeshPhysicalMaterial({color: 0x000000, roughness: 0.12, envMap: scene.environment, envMapIntensity: 0.12, blending: AdditiveBlending, transparent: true, depthWrite: false});
  // A bright line where the front face meets the bevel, and a darker one round the outside, so each card reads on a pale page
  const loop = shape => { const g = new BufferGeometry(); g.setAttribute('position', new Float32BufferAttribute(shape.getPoints(10).flatMap(q => [q.x, q.y, 0]), 3)); return g; };
  const inner = loop(rounded(W - BEVEL * 2, H - BEVEL * 2, RADIUS)), outer = loop(rounded(W + 0.012, H + 0.012, RADIUS + BEVEL));
  const cards = maps.map((map, i) => {
    map.colorSpace = SRGBColorSpace; map.anisotropy = sharp; map.minFilter = LinearMipmapLinearFilter;
    const card = new Group(), k = i - (PICTURES.length - 1) / 2;
    const picture = new Mesh(face, new MeshBasicMaterial({map})); picture.position.z = DEPTH + BEVEL + 0.003;
    const shine = new Mesh(face, gloss); shine.position.z = picture.position.z + 0.003;
    const front = new LineLoop(inner, new LineBasicMaterial({color: 0xffffff})), rim = new LineBasicMaterial({color: LINE}), back = new LineLoop(outer, rim), side = new LineLoop(outer, rim);
    front.position.z = DEPTH + BEVEL + 0.004; side.position.z = DEPTH;
    card.add(new Mesh(slab, glass), picture, shine, front, side, back);
    card.userData = {k, depth: -(Math.abs(k) * 2 + (k > 0 ? 1 : 0)) * 0.17};
    fan.add(card); return card;
  });

  const spread = open => { for (const c of cards) { const {k, depth} = c.userData, a = -k * STEP * open; c.rotation.z = a; c.position.set(-Math.sin(a) * REACH, (Math.cos(a) - 1) * REACH, depth); } };
  const REST = {x: -0.06, y: -0.36}, aim = {...REST}, now = {...REST};
  function size() {
    const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return;
    renderer.setSize(w, h, false); camera.aspect = w / h;
    // Step back until the whole open fan fits, whichever way the frame is narrow
    const half = Math.tan(camera.fov * Math.PI / 360); camera.position.set(0, -0.12, Math.max(4.25 / (half * camera.aspect), 2.75 / half) + 0.6); camera.updateProjectionMatrix(); wake();
  }

  // Draw only while something moves, the fan is on screen and the tab is open
  let frame = 0, seen = true, t0 = null, last = 0, drawn = 0;
  const ease = u => 1 - (1 - u) ** 4;
  function draw(t) {
    frame = 0; if (!seen || document.hidden) return;
    t0 ??= t; const dt = Math.min(0.05, (t - last) / 1000 || 0.016); last = t;
    const u = still ? 1 : Math.min(1, (t - t0) / OPEN_MS); spread(ease(u));
    const pull = 1 - Math.exp(-dt * 6); let left = 0;
    for (const a of ['x', 'y']) { now[a] += (aim[a] - now[a]) * pull; left += Math.abs(aim[a] - now[a]); }
    fan.rotation.set(now.x, now.y + (1 - ease(u)) * 0.5, 0);
    renderer.render(scene, camera); canvas.dataset.drawn = ++drawn;
    if (u < 1 || left > 0.0005) wake();
  }
  const wake = () => { if (!frame && seen && !document.hidden) frame = requestAnimationFrame(draw); };

  const stop = new AbortController(), on = (target, type, fn) => target.addEventListener(type, fn, {signal: stop.signal, passive: true});
  new ResizeObserver(size).observe(canvas);
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; last = 0; wake(); }).observe(canvas);
  on(document, 'visibilitychange', wake);
  on(canvas, 'webglcontextlost', () => { stop.abort(); seen = false; onLost?.(); });
  // The page around this frame moves the pointer, so the fan can lean without covering any button
  if (!still) on(parent, 'pointermove', e => { if (e.pointerType === 'touch') return; aim.y = REST.y + (e.clientX / parent.innerWidth - 0.5) * 0.34; aim.x = REST.x + (e.clientY / parent.innerHeight - 0.5) * 0.16; wake(); });
  addEventListener('pagehide', () => { stop.abort(); renderer.dispose(); }, {once: true});
  size(); await renderer.compileAsync(scene, camera); wake();
}
