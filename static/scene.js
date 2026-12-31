/* Real-time 3D sea bridge with a diesel passenger train (three.js). */
(() => {
const box = document.getElementById('scene');
if (!box) return;
let loop, horn;
const btn = document.getElementById('sound');
btn.onclick = () => {
  if (!loop) { loop = new Audio('/static/sound/train.wav'); loop.loop = true; loop.volume = .35; horn = new Audio('/static/sound/horn.wav'); horn.volume = .3; }
  const on = loop.paused;
  if (on) { loop.play(); horn.play(); } else { loop.pause(); horn.pause(); }
  btn.textContent = on ? '🔊 Sound on (tap to mute)' : '🔇 Sound off';
};
if (!window.THREE) return;
let R;
try { R = new THREE.WebGLRenderer({antialias: true}); } catch (e) { return; }   // CSS picture remains
R.setPixelRatio(Math.min(devicePixelRatio, 2));
R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFSoftShadowMap;
R.toneMapping = THREE.ACESFilmicToneMapping; R.outputColorSpace = THREE.SRGBColorSpace;
box.appendChild(R.domElement);
const S = new THREE.Scene(), cam = new THREE.PerspectiveCamera(38, 1, .1, 2000);
const canvas = (w, h, draw) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d')); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
S.background = canvas(1024, 512, g => {
  const sky = g.createLinearGradient(0, 0, 0, 512); sky.addColorStop(0, '#2866ad'); sky.addColorStop(.75, '#b9d8ee'); g.fillStyle = sky; g.fillRect(0, 0, 1024, 512);
  for (let n = 0; n < 14; n++) { const cx = Math.random()*1024, cy = 60 + Math.random()*250;
    for (let i = 0; i < 45; i++) { const x = cx + (Math.random()-.5)*190, y = cy + (Math.random()-.5)*42, r = 12 + Math.random()*28;
      const p = g.createRadialGradient(x, y, 0, x, y, r); p.addColorStop(0, 'rgba(255,255,255,.55)'); p.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = p; g.fillRect(x-r, y-r, r*2, r*2); } }
});
S.fog = new THREE.Fog('#b9d8ee', 90, 420);
S.add(new THREE.HemisphereLight('#dbeeff', '#2c4a5c', 1.5));
const sun = new THREE.DirectionalLight('#fff1d6', 2.6); sun.position.set(25, 35, 30); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, {left: -60, right: 60, top: 30, bottom: -30}); S.add(sun);
const mats = {}, mat = (c, m = .2, r = .65) => mats[c+m] ||= new THREE.MeshStandardMaterial({color: c, metalness: m, roughness: r});
const put = (geo, m, x, y, z, to = S) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; to.add(o); return o; };
const cube = (w, h, d, c, x, y, z, to) => put(new THREE.BoxGeometry(w, h, d), mat(c), x, y, z, to);
const rod = (r, l, c, x, y, z, to) => put(new THREE.CylinderGeometry(r, r, l, 18), mat(c, .5), x, y, z, to);
// sea
const seaGeo = new THREE.PlaneGeometry(900, 900, 180, 180); seaGeo.rotateX(-Math.PI/2);
const sea = put(seaGeo, mat('#1d5873', .55, .28), 0, -7, 0); sea.castShadow = false;
// bridge: deck girder, piers, sleepers, rails
cube(400, .9, 4.2, '#6d6660', 0, -1, 0);
for (let x = -200; x < 200; x += 2) { cube(.18, 1.25, .12, '#4f4a46', x, -1, 2.16); if (x % 14 === 0) { cube(3, 5.6, 3.6, '#8d8578', x, -4.6, 0); cube(3.8, .7, 4.8, '#a49b8c', x, -1.8, 0); } }
for (let x = -150; x < 150; x += .9) cube(.35, .18, 3.4, '#3b2f27', x, -.45, 0);
for (const z of [-.85, .85]) cube(400, .18, .14, '#b9bec3', 0, -.27, z);
// distant lift span
for (const x of [-92, -68]) for (const z of [-3, 3]) { cube(.6, 20, .6, '#e8edf2', x, 8, z); }
for (let y = 3; y <= 18; y += 5) for (const z of [-3, 3]) { cube(24, .35, .35, '#e8edf2', -80, y, z); cube(24.5, .25, .25, '#e8edf2', -80, y-2.5, z).rotation.z = y % 2 ? .2 : -.2; }
// rolling stock
const train = new THREE.Group(), wheels = []; S.add(train);
const bogie = (x, g) => { cube(3, .35, 1.9, '#1b1d20', x, .65, 0, g); for (const dx of [-.9, .9]) for (const z of [-.9, .9]) { const w = rod(.55, .22, '#26282c', x+dx, .38, z, g); w.rotation.x = Math.PI/2; cube(.75, .08, .06, '#8b9096', 0, 0, 0, w).position.set(0, .13, 0); wheels.push(w); } };
const loco = new THREE.Group(); train.add(loco);
cube(12.6, .35, 2.7, '#a8231c', 0, 1.15, 0, loco); cube(12, .5, 2.2, '#17191c', 0, .9, 0, loco);
cube(6.4, 2, 1.7, '#1f5a3c', -2.4, 2.35, 0, loco); cube(2.6, 2.9, 2.6, '#1f5a3c', 2.1, 2.8, 0, loco); cube(2.3, 1.6, 1.7, '#1f5a3c', 4.6, 2.15, 0, loco);
cube(2.8, .18, 2.75, '#d9d4c3', 2.1, 4.33, 0, loco); cube(6.5, .15, 1.8, '#143c28', -2.4, 3.42, 0, loco);
for (const z of [-1.32, 1.32]) { cube(1.9, .75, .05, '#9fc4da', 2.1, 3.45, z, loco); cube(12.4, .07, .05, '#e8e6df', 0, 2.3, z, loco); for (let x = -6; x <= 6; x += 1.2) rod(.035, 1, '#e8e6df', x, 1.8, z, loco); }
for (const z of [-.87, .87]) { cube(6.4, .22, .04, '#e6c54a', -2.4, 2, z, loco); for (let x = -5.2; x < .5; x += .45) cube(.14, .9, .05, '#143c28', x, 2.75, z, loco); }
for (const z of [-.45, .45]) cube(.06, .5, .6, '#cfe3f0', 3.42, 3.5, z, loco);
for (const x of [-4.8, -3.2, -1.6]) rod(.45, .25, '#22262a', x, 3.6, 0, loco);
for (const z of [-.8, .8]) { const b = rod(.2, .7, '#2a2a2a', 6.6, 1.15, z, loco); b.rotation.z = Math.PI/2; }
for (let i = 0; i < 5; i++) cube(.15, .1, 2.5 - i*.1, '#a8231c', 6.35 + i*.1, .9 - i*.17, 0, loco);
bogie(-3.9, loco); bogie(3.9, loco);
const side = canvas(512, 128, g => { g.fillStyle = '#2458a6'; g.fillRect(0, 0, 512, 128); g.fillStyle = '#e8ecf2'; g.fillRect(0, 30, 512, 52); g.fillStyle = '#17212e'; for (let x = 24; x < 490; x += 40) g.fillRect(x, 38, 28, 34); g.fillStyle = '#d9b84a'; g.fillRect(0, 98, 512, 5); });
const body = new THREE.MeshStandardMaterial({map: side, roughness: .45, metalness: .25}), end = mat('#2458a6');
for (let i = 1; i <= 8; i++) {
  const c = new THREE.Group(); c.position.x = -i*13 + .2; train.add(c);
  put(new THREE.BoxGeometry(12.4, 2.7, 2.6), [end, end, end, end, body, body], 0, 2.5, 0, c);
  const roof = put(new THREE.CylinderGeometry(1.3, 1.3, 12.4, 20, 1, false, 0, Math.PI), mat('#8f969e', .5, .5), 0, 3.85, 0, c); roof.rotation.z = Math.PI/2; roof.scale.x = .35;
  cube(.7, 2.2, 1.6, '#1c1e22', 6.4, 2.3, 0, c); bogie(-4.2, c); bogie(4.2, c);
}
const size = () => { const w = box.clientWidth, h = box.clientHeight; R.setSize(w, h); cam.aspect = w/h; cam.fov = w < h ? 62 : 38; cam.updateProjectionMatrix(); };
addEventListener('resize', size); size();
const clock = new THREE.Clock(), pos = seaGeo.attributes.position;
let t = 0;
R.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), .05); t += dt;
  // the train arrives from the left, slows into frame, then repeats
  const k = (t % 34) / 34, x = k < .3 ? -75 + 82*(1 - Math.pow(1 - k/.3, 2)) : 7 + Math.pow((k - .3)/.7, 2)*190;
  const v = (x - train.position.x) / .55; train.position.x = x; wheels.forEach(w => { if (Math.abs(v) < 40) w.rotation.y -= v*dt*.55; });
  for (let i = 0; i < pos.count; i++) { const a = pos.getX(i), b = pos.getZ(i); pos.setY(i, Math.sin(a*.18 + t*1.4)*.28 + Math.sin(b*.27 + a*.07 + t*1.9)*.22); }
  pos.needsUpdate = true; seaGeo.computeVertexNormals();
  cam.position.set(20 + Math.sin(t*.15)*1.5, 1.6, 17); cam.lookAt(-3, 3.2, 0);
  R.render(S, cam);
});
})();
