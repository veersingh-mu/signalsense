/**
 * Crossroads: a four-arm junction on a plinth, traffic on the left, with
 * queues of different lengths. The arm under the pointer gets the green: its
 * signal turns bright and its queue pulls forward, staggered from the stop
 * line back. At rest the longest queue holds it. The slider is the stagger, ms.
 */
const {
  Cam, circ, disposer, facing, fit, hull, mk, open, place, pointer, poly, prism, proj, put,
  register, ringAt, rings, run, seg, solid, tdone, tset, tval, tween, unproj,
} = HL;

const EDGE = 62, ROAD = 18, STOP = 19, GAP = 2.5, GO = 17, HOLD = 7;
const BUS = { len: 23, half: 6.4 }, CAR = { len: 16, half: 6 }, AUTO = { len: 11, half: 4.8 };
const LONGEST = 1;

/** Each arm: its name, its outward direction, and its queue from the stop line back. */
const ARMS = [
  { name: "north", o: [0, -1], queue: [CAR, AUTO] },
  { name: "east", o: [1, 0], queue: [BUS, CAR] },
  { name: "south", o: [0, 1], queue: [AUTO, CAR] },
  { name: "west", o: [-1, 0], queue: [CAR] },
];

/** Arm coordinates to the ground: t outward from the middle, s to the left of the traffic coming in. */
const at = ([ox, oy], t, s) => [ox * t - oy * s, oy * t + ox * s];

function mount({ stage, svg, read }, value) {
  const bag = disposer();
  let stag = value;
  const C = Cam(45, 0.5, 1.74);
  fit(C, [[-EDGE, -EDGE, 0], [EDGE, EDGE, -9], [EDGE, -EDGE, 0], [-EDGE, EDGE, 0], [-26, -26, 27]], 200, 166);
  const P = proj(C), front = facing(C);
  const g = mk("g", {}, svg);
  const line = (d, cls, parent = g) => mk("path", { d, class: cls }, parent);

  /** A box on the ground given by two corners, whichever way round they come. */
  const box = (a, b, r, inset) => rings(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1]), r, inset);
  const block = (a, b, r, inset, z0, z1, parent = g) => {
    const s = solid(parent);
    put(s, prism(P, front, ...box(a, b, r, inset), z0, z1));
    return s;
  };
  /** A solid whose top is smaller than its foot: a cabin, a hood. */
  const taper = (foot, top, inset, z0, z1, parent) => {
    const [f] = box(...foot, 1.6, 0.6), [t, inner] = box(...top, 1.4, inset);
    put(solid(parent), { sil: poly(hull(ringAt(P, f, z0).concat(ringAt(P, t, z1)))), crease: open(ringAt(P, run(inner, front), z1)) });
  };

  // the ground: plinth, four kerbed corners, and the paint on each arm
  block([-EDGE, -EDGE], [EDGE, EDGE], 9, 1.6, -9, 0);
  for (const [x, y] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const [k] = box([x * ROAD, y * ROAD], [x * 57, y * 57], 6, 1);
    line(poly(ringAt(P, k, 0)), "lo");
  }
  for (const { o } of ARMS) {
    const p = (t, s) => P(...at(o, t, s), 0);
    line(seg(p(STOP + 2, 0), p(57, 0)), "dash");
    line(seg(p(STOP - 1.5, 1.5), p(STOP - 1.5, ROAD - 1.5)), "nf");
  }

  /** One vehicle standing in its queue, its nose at t0; the group slides, its paths never change. */
  function vehicle(o, kind, t0, parent) {
    const grp = mk("g", {}, parent), mid = ROAD / 2, { len, half } = kind;
    const c = (t, s) => at(o, t0 + t, mid + s);
    if (kind === BUS) {
      block(c(0, -half), c(len, half), 1.8, 0.9, 1, 16, grp);
      const [w] = box(c(0, -half), c(len, half), 1.8, 0.9);
      line(open(ringAt(P, run(w, front), 9)), "nf lo", grp);
    } else if (kind === CAR) {
      block(c(0, -half), c(len, half), 2.4, 0.8, 1, 6.6, grp);
      taper([c(3.6, -half + 0.7), c(len - 1.2, half - 0.7)], [c(5.6, -half + 1.6), c(len - 2.6, half - 1.6)], 0.6, 6.6, 11.6, grp);
    } else {
      taper([c(0, -half), c(len, half)], [c(2.6, -half + 0.6), c(len - 0.4, half - 0.6)], 0.7, 1, 13, grp);
    }
    return { grp, x: tween(0), last: null };
  }

  /** A signal on the left kerb: a post, a round head and three lamps, red at the top. */
  function signal(o, parent) {
    const [x, y] = at(o, STOP + 3, ROAD + 7);
    const ring = (r) => circ(r, 28).map((q) => ({ ...q, u: q.u + x, v: q.v + y }));
    const s = solid(parent), post = solid(parent), head = solid(parent);
    put(s, prism(P, front, ring(2.6), ring(1.9), 0, 1.4));
    put(post, prism(P, front, ring(0.8), ring(0.5), 1.4, 12));
    put(head, prism(P, front, ring(3.7), ring(2.8), 11, 27));
    const lamps = [22.2, 17.8, 13.4].map((z) => place2(mk("circle", { r: 1.7, class: "dot off" }, parent), P(x + 2.6, y + 2.6, z)));
    return { sils: [post.sil, head.sil], lamps };
  }
  const place2 = (el, p) => { place(el, p); return el; };

  // back to front: the lanes never cross, so one fixed order holds in every pose
  const arms = ARMS.map((a) => ({ ...a, cars: [], sig: null }));
  const queue = (i) => {
    const a = arms[i], away = a.o[0] + a.o[1] < 0;
    let t = STOP;
    const spots = a.queue.map((kind) => { const spot = { kind, t }; t += kind.len + GAP; return spot; });
    const layer = mk("g", {}, g), made = [];
    (away ? spots.slice().reverse() : spots).forEach((s) => made.push(vehicle(a.o, s.kind, s.t, layer)));
    a.cars = away ? made.reverse() : made;
  };
  const post = (i) => { arms[i].sig = signal(arms[i].o, mk("g", {}, g)); };
  post(3); queue(3); queue(0); post(0);
  post(2); queue(2); queue(1); post(1);

  const target = (i, act) => (act < 0 ? (i === LONGEST ? HOLD : 0) : i === act ? GO : 0);
  arms[LONGEST].cars.forEach((v) => { v.x = tween(HOLD); });

  const B = register(stage, (_dt, now) => {
    let moving = false;
    for (const a of arms) for (const v of a.cars) {
      const d = tval(v.x, now);
      if (!tdone(v.x, now)) moving = true;
      if (d === v.last) continue;
      v.last = d;
      const from = P(0, 0, 0), to = P(-a.o[0] * d, -a.o[1] * d, 0);
      v.grp.setAttribute("transform", `translate(${(to[0] - from[0]).toFixed(2)} ${(to[1] - from[1]).toFixed(2)})`);
    }
    return moving;
  });
  bag.add(B.unregister);

  /** The bright signal: green for one arm, red for the rest. */
  function light(green) {
    arms.forEach(({ sig }, i) => {
      sig.sils.forEach((el) => el.classList.toggle("hi", i === green));
      sig.lamps.forEach((el, k) => el.setAttribute("class", i === green ? (k === 2 ? "dot" : "dot off") : k === 0 ? "dot m" : "dot off"));
    });
  }

  let act = -1;
  function setActive(a) {
    if (a === act) return;
    const now = performance.now();
    act = a;
    arms.forEach((arm, i) => arm.cars.forEach((v, k) => tset(v.x, target(i, a), now, k * stag)));
    light(a < 0 ? LONGEST : a);
    read.textContent = a < 0 ? "rest" : arms[a].name;
    B.wake();
  }

  /** The arm under the point, on the ground, which never moves; -1 off the plinth. */
  function hit([sx, sy]) {
    const [x, y] = unproj(C, sx, sy, 4);
    if (Math.max(Math.abs(x), Math.abs(y)) > EDGE + 4) return -1;
    return Math.abs(x) > Math.abs(y) ? (x > 0 ? 1 : 3) : y > 0 ? 2 : 0;
  }

  light(LONGEST);
  bag.add(pointer(stage, { move: (p) => setActive(hit(p)), leave: () => setActive(-1) }));
  bag.add(() => svg.replaceChildren());
  return { set: (v) => { stag = v; }, destroy: bag.dispose };
}

hairline({
  name: "crossroads",
  means: "A four-way junction: the road under the pointer gets the green, and its queue pulls forward from the stop line.",
  rules: [2, 4, 5, 8],
  range: [0, 60, 120],
  tour: [[249, 133], [249, 183], [151, 183], [151, 133], null],
  mount,
});
