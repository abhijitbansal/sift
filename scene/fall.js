// The home page scene. One block per item the week considered; scroll drives everything.
//
// Every frame is a pure function of scroll progress, so scrubbing back always
// replays exactly. Nothing here is needed to read the page: if WebGL, motion or
// frame rate is not available, the section stays (or goes back to being) a still image.
import {
  AmbientLight, BoxGeometry, Color, DirectionalLight, EdgesGeometry, Group,
  InstancedMesh, LineBasicMaterial, LineSegments, MathUtils, Matrix4, Mesh,
  MeshBasicMaterial, MeshLambertMaterial, PerspectiveCamera, PlaneGeometry,
  Quaternion, Scene, Vector3, WebGLRenderer, DoubleSide, BufferGeometry, Float32BufferAttribute,
} from 'three';

const PLANE = 6.4;          // half-width of the sieve
const FLOOR = -7;           // where the stories land
const SLOW_FRAME_MS = 1000 / 50;
const CAPTIONS = [0.2, 0.5, 0.76]; // progress at which each caption gives way to the next

const { clamp, lerp, smoothstep } = MathUtils;
const span = (p, from, to) => clamp((p - from) / (to - from), 0, 1);

// Seeded, so a week always falls the same way.
function random(seedText) {
  let state = 2166136261;
  for (const char of seedText) state = Math.imul(state ^ char.charCodeAt(0), 16777619);
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function plan(data) {
  const next = random(data.week);
  const columns = Math.ceil(Math.sqrt(data.total));
  const pitch = (PLANE * 1.7) / columns;
  const slots = data.blocks.map((_, i) => i);
  for (let i = slots.length - 1; i > 0; i -= 1) {
    const j = Math.floor(next() * (i + 1));
    [slots[i], slots[j]] = [slots[j], slots[i]];
  }
  const led = new Set();
  const blocks = data.blocks.map((story, i) => {
    const slot = slots[i];
    const leads = story > 0 && !led.has(story);
    if (leads) led.add(story);
    const rest = new Vector3(
      ((slot % columns) - (columns - 1) / 2) * pitch,
      0.3,
      (Math.floor(slot / columns) - (columns - 1) / 2) * pitch,
    );
    const angle = next() * Math.PI * 2;
    return {
      story, leads, rest,
      start: new Vector3((next() - 0.5) * 15, 3 + next() * 8, (next() - 0.5) * 11),
      out: new Vector3(Math.cos(angle) * 11, -13 - next() * 5, Math.sin(angle) * 9),
      axis: new Vector3(next() - 0.5, next() - 0.5, next() - 0.5).normalize(),
      turns: 3 + next() * 5,
      delay: next(),
      size: Math.min(pitch * 0.62, 0.62) * (0.8 + next() * 0.3),
      shade: Math.floor(next() * 5),
    };
  });
  // A story no item points at still has to land.
  data.stories.forEach((_, i) => {
    if (led.has(i + 1) || !blocks.length) return;
    blocks.push({ ...blocks[0], story: i + 1, leads: true, rest: new Vector3(0, 0.3, 0) });
  });
  return blocks;
}

const landing = (story) => {
  const index = story - 1;
  return new Vector3(((index % 5) - 2) * 2.3, FLOOR, (Math.floor(index / 5) - 0.5) * 2.5);
};

const position = new Vector3();
const spin = new Quaternion();
const scale = new Vector3();

// Where one block is, how it is turned and how big it is, at progress p.
function pose(block, p, into) {
  const fall = span(p, 0.03 + block.delay * 0.17, 0.2 + block.delay * 0.17);
  const landed = fall * fall;
  position.lerpVectors(block.start, block.rest, landed);
  // Ends at zero, so every block comes to rest square on the sieve.
  let turn = (1 - landed) * block.turns;
  let size = block.size;

  if (block.story === 0) {
    const leave = span(p, 0.5 + block.delay * 0.12, 0.74 + block.delay * 0.12);
    const slide = smoothstep(leave, 0, 1);
    position.x += block.out.x * slide;
    position.z += block.out.z * slide;
    position.y += block.out.y * leave * leave;
    turn += leave * block.turns;
    size *= 1 - smoothstep(leave, 0.6, 1);
  } else {
    const target = landing(block.story);
    const gather = smoothstep(p, 0.5, 0.68);
    const drop = span(p, 0.68 + (block.story - 1) * 0.012, 0.84 + (block.story - 1) * 0.012);
    position.x = lerp(position.x, target.x, gather);
    position.z = lerp(position.z, target.z, gather);
    position.y = lerp(position.y, FLOOR, drop * drop);
    turn += Math.sin(drop * Math.PI) * 1.4;
    const merged = smoothstep(p, 0.6, 0.68);
    size = block.leads ? lerp(size, 1.25, merged) : size * (1 - merged);
  }
  spin.setFromAxisAngle(block.axis, turn);
  into.compose(position, spin, scale.setScalar(Math.max(size, 0.0001)));
}

function sieve() {
  const cells = 10;
  const points = [];
  for (let i = 0; i <= cells; i += 1) {
    const at = -PLANE + (i * 2 * PLANE) / cells;
    points.push(-PLANE, 0, at, PLANE, 0, at, at, 0, -PLANE, at, 0, PLANE);
  }
  const grid = new BufferGeometry();
  grid.setAttribute('position', new Float32BufferAttribute(points, 3));
  const group = new Group();
  const lines = new LineSegments(grid, new LineBasicMaterial({ transparent: true, opacity: 0.32 }));
  const glass = new Mesh(
    new PlaneGeometry(PLANE * 2, PLANE * 2),
    new MeshBasicMaterial({ transparent: true, opacity: 0.07, side: DoubleSide, depthWrite: false }),
  );
  glass.rotation.x = -Math.PI / 2;
  const rim = new LineSegments(
    new EdgesGeometry(new BoxGeometry(PLANE * 2, 0.12, PLANE * 2)),
    new LineBasicMaterial(),
  );
  group.add(glass, lines, rim);
  return { group, lines, glass, rim };
}

function themeColors() {
  const style = getComputedStyle(document.documentElement);
  const read = (name) => new Color(style.getPropertyValue(name).trim());
  return {
    accent: read('--accent'),
    glass: read('--glass'),
    noise: [0, 1, 2, 3, 4].map((i) => read(`--iso-noise-${i}-top`)),
    category: (name) => read(`--cat-${name.replaceAll('_', '-')}`),
  };
}

function mount(section, data) {
  const art = section.querySelector('.fall-art');
  const captions = [...section.querySelectorAll('.fall-steps li')];
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-hidden', 'true');
  art.append(canvas);

  // Rank numbers that sit on the landed blocks and jump to their story. The same
  // links exist in the list below, so these stay out of the tab order.
  const numbers = data.stories.map((_, i) => {
    const link = document.createElement('a');
    link.className = 'fall-number';
    link.href = `#story-${i + 1}`;
    link.textContent = String(i + 1);
    link.tabIndex = -1;
    link.setAttribute('aria-hidden', 'true');
    art.append(link);
    return link;
  });

  const world = new Scene();
  const camera = new PerspectiveCamera(38, 1, 0.1, 120);
  const sun = new DirectionalLight(0xffffff, 2.6);
  sun.position.set(-6, 12, 8);
  world.add(new AmbientLight(0xffffff, 1.5), sun);

  const blocks = plan(data);
  const mesh = new InstancedMesh(new BoxGeometry(1, 1, 1), new MeshLambertMaterial(), blocks.length);
  mesh.frustumCulled = false;
  const floorSieve = sieve();
  world.add(mesh, floorSieve.group);

  const matrix = new Matrix4();
  const color = new Color();
  const focus = new Vector3();
  const spot = new Vector3();
  let colors = themeColors();
  let width = 0;
  let height = 0;
  let shown = -1;
  let visible = false;
  let frame = 0;
  let ratio = Math.min(window.devicePixelRatio, 2);
  let slow = 0;
  let previous = 0;

  function paint() {
    floorSieve.lines.material.color.copy(colors.glass);
    floorSieve.glass.material.color.copy(colors.glass);
    floorSieve.rim.material.color.copy(colors.accent);
  }

  function resize() {
    width = art.clientWidth;
    height = art.clientHeight;
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    // A narrow screen needs to stand further back to fit the sieve.
    camera.userData.distance = 27 * Math.max(1, 1.05 / camera.aspect);
    camera.updateProjectionMatrix();
    shown = -1;
  }

  function draw(p) {
    // Colour arrives as the ranking happens: until then every item looks alike.
    const reveal = smoothstep(p, 0.38, 0.52);
    blocks.forEach((block, i) => {
      pose(block, p, matrix);
      mesh.setMatrixAt(i, matrix);
      color.copy(colors.noise[block.shade]);
      if (block.story) color.lerp(colors.category(data.stories[block.story - 1]), reveal);
      mesh.setColorAt(i, color);
    });
    mesh.instanceMatrix.needsUpdate = true;
    mesh.instanceColor.needsUpdate = true;

    const down = smoothstep(p, 0.56, 0.9);
    const orbit = lerp(-0.75, 0.42, smoothstep(p, 0.05, 0.9));
    const { distance } = camera.userData;
    const lift = lerp(0.62, 0.72, down);
    focus.set(0, lerp(1.6, FLOOR + 0.4, down), 0);
    const reach = distance * lerp(1, 0.86, down);
    camera.position.set(
      focus.x + Math.sin(orbit) * Math.cos(lift) * reach,
      focus.y + Math.sin(lift) * reach,
      focus.z + Math.cos(orbit) * Math.cos(lift) * reach,
    );
    camera.lookAt(focus);
    // On wide screens leave the left side to the captions.
    const shift = camera.aspect > 1.2 ? -width * 0.14 : 0;
    const raise = camera.aspect > 1.2 ? 0 : height * 0.1;
    camera.setViewOffset(width, height, shift, raise, width, height);
    renderer.render(world, camera);

    const arrived = smoothstep(p, 0.92, 0.97);
    numbers.forEach((link, i) => {
      link.style.opacity = arrived;
      link.style.visibility = arrived ? 'visible' : 'hidden';
      if (!arrived) return;
      spot.copy(landing(i + 1));
      spot.y += 0.63; // the middle of the block's top face
      spot.project(camera);
      link.style.transform = `translate(${((spot.x + 1) / 2) * width}px, ${((1 - spot.y) / 2) * height}px)`;
    });

    const step = CAPTIONS.filter((at) => p >= at).length;
    captions.forEach((caption, i) => caption.classList.toggle('is-on', i === step));
  }

  const progress = () => {
    const rect = section.getBoundingClientRect();
    return clamp(-rect.top / (rect.height - window.innerHeight), 0, 1);
  };

  // Drop resolution first; if that is not enough, go back to the still image.
  function watchSpeed(now) {
    const elapsed = now - previous;
    previous = now;
    // One long gap is a pause, such as a hidden tab; a run of them is a device
    // drawing a few frames a second.
    const penalty = elapsed > 250 ? 12 : elapsed > SLOW_FRAME_MS * 1.15 ? 1 : -1;
    slow = clamp(slow + penalty, 0, 45);
    if (slow < 45) return true;
    slow = 0;
    if (ratio > 1) {
      ratio = 1;
      resize();
      return true;
    }
    return false;
  }

  function tick(now) {
    frame = 0;
    if (!visible) return;
    const p = progress();
    if (p !== shown) {
      if (!watchSpeed(now)) {
        stop();
        return;
      }
      shown = p;
      draw(p);
    } else {
      previous = now;
    }
    frame = requestAnimationFrame(tick);
  }

  const wake = () => { if (!frame && visible) frame = requestAnimationFrame(tick); };
  const cleanup = new AbortController();
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    wake();
  });

  function recolor() {
    colors = themeColors();
    paint();
    shown = -1;
    wake();
  }
  const themeWatch = new MutationObserver(recolor);

  function stop() {
    // Collapsing the tall section must not move what the reader is looking at.
    const before = section.getBoundingClientRect();
    visible = false;
    cancelAnimationFrame(frame);
    cleanup.abort();
    observer.disconnect();
    themeWatch.disconnect();
    canvas.remove();
    numbers.forEach((link) => link.remove());
    renderer.dispose();
    section.classList.remove('is-live', 'is-ready');
    const after = section.getBoundingClientRect();
    if (before.bottom <= 0) window.scrollBy({ top: after.bottom - before.bottom, behavior: 'instant' });
    else if (before.top < 0) window.scrollBy({ top: after.top, behavior: 'instant' });
  }

  const { signal } = cleanup;
  window.addEventListener('resize', () => { resize(); wake(); }, { signal });
  matchMedia('(prefers-color-scheme: light)').addEventListener('change', recolor, { signal });
  matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', stop, { signal });
  canvas.addEventListener('webglcontextlost', stop, { signal });
  themeWatch.observe(document.documentElement, { attributeFilter: ['data-theme'] });

  try {
    resize();
    paint();
    draw(progress());
  } catch (error) {
    stop();
    throw error;
  }
  section.classList.add('is-ready');
  observer.observe(section);
}

function start() {
  const section = document.getElementById('fall');
  const source = document.getElementById('fall-data');
  if (!section || !source) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  // A reader already past this point keeps the page they are reading.
  if (section.getBoundingClientRect().top < 0) return;
  section.classList.add('is-live');
  try {
    mount(section, JSON.parse(source.textContent));
  } catch (error) {
    section.classList.remove('is-live', 'is-ready');
    section.querySelectorAll("canvas, .fall-number").forEach((node) => node.remove());
    console.warn('Sift scene unavailable, showing the still image.', error);
  }
}

start();
