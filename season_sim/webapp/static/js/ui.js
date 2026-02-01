import { fetchEvents, fetchRaceMeta, fetchTrack } from './api.js';
import { RaceEngine } from './race_engine.js';
import { drawTrack, drawCars, updateLeaderboard } from './renderer.js';

const eventSelect = document.getElementById('event');
const playBtn = document.getElementById('play');
const pauseBtn = document.getElementById('pause');
const loadBtn = document.getElementById('load');
const speedInput = document.getElementById('speed');
const leaderboard = document.getElementById('leaderboard');
const trackCanvas = document.getElementById('track');
const hudEvent = document.getElementById('hud-event');
const hudLap = document.getElementById('hud-lap');
const hudTime = document.getElementById('hud-time');
const hudState = document.getElementById('hud-state');
const driverCards = document.getElementById('driver-cards');
const scrubber = document.getElementById('scrubber');
const scrubberContainer = document.getElementById('scrubber-container');
const scBanner = document.getElementById('sc-banner');
const trailToggle = document.getElementById('trails');
const toast = document.getElementById('toast');

const trackCtx = trackCanvas.getContext('2d');

let engine = null;
let track = null;
let transform = null;
let colorsByDriver = {};
let raf = null;
let history = [];
let lastPositions = {};
let lastToastTime = 0;
let lastFrame = null;
let camera = { x: 0, y: 0, zoom: 1 };

function fmtTime(t) {
  const m = Math.floor(t / 60);
  const s = (t % 60).toFixed(1).padStart(4, '0');
  return `${m}:${s}`;
}

function showToast(msg) {
  const now = Date.now();
  if (now - lastToastTime < 1500) return;
  lastToastTime = now;
  toast.textContent = msg;
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 1200);
}

function computeSpeed(curr, prev) {
  if (!prev) return null;
  const dt = curr.t - prev.t;
  if (dt <= 0) return null;
  return (curr.s - prev.s) / dt * 3.6;
}

function renderDriverCards(frame) {
  if (!driverCards || !frame || !frame.drivers) return;
  
  // Recalculate positions from track distance (same logic as leaderboard)
  const trackLen = frame.track_length || frame.track_length_m || 5000;
  const driversWithDist = frame.drivers.map(d => ({
    ...d,
    totalDistance: d.total_distance != null
      ? d.total_distance
      : ((d.lap || 1) - 1) * trackLen + (d.s || 0)
  }));
  
  const byDist = [...driversWithDist].sort((a, b) => b.totalDistance - a.totalDistance);
  const posMap = new Map();
  byDist.forEach((d, idx) => posMap.set(d.driver, idx + 1));
  
  const corrected = driversWithDist.map(d => ({ ...d, position: posMap.get(d.driver) }));
  const sorted = corrected.sort((a, b) => a.position - b.position);
  
  const top = sorted.slice(0, 3);
  driverCards.innerHTML = '';
  top.forEach(d => {
    const prev = lastFrame && lastFrame.drivers ? lastFrame.drivers.find(x => x.driver === d.driver) : null;
    const speed = prev ? computeSpeed({ t: frame.t, s: d.s }, { t: lastFrame.t, s: prev.s }) : null;
    const ahead = d.gap_ahead != null ? `+${Math.round(d.gap_ahead)}m` : 'N/A';
    const behind = d.gap_to_leader != null ? `+${Math.round(d.gap_to_leader)}m` : 'N/A';
    const color = colorsByDriver[d.driver] || '#e5e7eb';
    const card = document.createElement('div');
    card.className = 'driver-card';
    card.innerHTML = `
      <div class="card-header">
        <div class="card-title" style="color:${color}">Driver: ${d.driver}</div>
        <div class="card-state" style="color:${color}">P${d.position}</div>
      </div>
      <div class="card-body">
        <div class="stat"><span>Speed</span><span>${speed ? speed.toFixed(0) + ' km/h' : '—'}</span></div>
        <div class="stat"><span>DRS</span><span>OFF</span></div>
        <div class="stat"><span>Ahead</span><span>${ahead}</span></div>
        <div class="stat"><span>Behind</span><span>${behind}</span></div>
      </div>
    `;
    driverCards.appendChild(card);
  });
}

async function loadRace() {
  const event = eventSelect.value;
  if (!event) return;
  if (engine) {
    engine.playing = false;
    if (raf) cancelAnimationFrame(raf);
  }
  const meta = await fetchRaceMeta(event);
  const fps = meta.fps || 30;
  track = await fetchTrack(event);

  colorsByDriver = {};
  (meta.drivers || []).forEach(d => { colorsByDriver[d.abbr] = d.color; });

  engine = new RaceEngine(event, fps);
  await engine.prime();

  camera = { x: 0, y: 0, zoom: 1 };
  transform = drawTrack(trackCtx, track, 'GREEN', camera);

  history = [];
  renderFrame(engine.currentFrame());
  generateTimelineMarkers();

  hudEvent.textContent = `${meta.event} — ${meta.session}`;
  scrubber.max = 0;
}

function generateTimelineMarkers() {
  const old = scrubberContainer.querySelectorAll('.marker');
  old.forEach(el => el.remove());

  const frames = engine.frames;
  if (!frames || frames.length === 0) return;

  const maxTime = frames[frames.length - 1].t;
  let lastState = 'GREEN';

  frames.forEach(f => {
    if (f.race_state !== lastState) {
      if (f.race_state === 'SC' || f.race_state === 'VSC') {
        const pct = (f.t / maxTime) * 100;
        const m = document.createElement('div');
        m.className = `marker ${f.race_state.toLowerCase()}`;
        m.style.left = `${pct}%`;
        m.title = `${f.race_state} at Lap ${f.lap}`;
        scrubberContainer.appendChild(m);
      }
      lastState = f.race_state;
    }
  });
}

function renderFrame(frame) {
  if (!frame) return;

  transform = drawTrack(trackCtx, track, frame.race_state, camera) || transform;
  drawCars(trackCtx, frame, transform, colorsByDriver, history);
  updateLeaderboard(leaderboard, frame, 'POS', colorsByDriver);

  if (trailToggle && trailToggle.checked) {
    history.push(frame);
    if (history.length > 150) history.shift();
  } else {
    history = [];
  }

  if (frame && frame.drivers) {
    const trackLen = frame.track_length || frame.track_length_m || 5000;
    const byDist = [...frame.drivers].map(d => ({
      ...d,
      totalDist: d.total_distance != null
        ? d.total_distance
        : ((d.lap || 1) - 1) * trackLen + (d.s || 0)
    })).sort((a, b) => b.totalDist - a.totalDist);
    const posMap = new Map();
    byDist.forEach((d, idx) => posMap.set(d.driver, idx + 1));
    
    const curr = {};
    byDist.forEach(d => curr[d.driver] = posMap.get(d.driver));
    
    for (const drv in curr) {
      const prev = lastPositions[drv];
      if (prev && curr[drv] < prev) {
        showToast(`Overtake! ${drv} P${prev} → P${curr[drv]}`);
        break;
      }
    }
    lastPositions = curr;
  }

  hudLap.textContent = `Lap ${frame.lap}`;
  const spd = parseFloat(speedInput.value || '1');
  hudTime.textContent = `Race Time: ${fmtTime(frame.t)} (x${spd.toFixed(1)})`;
  hudState.textContent = frame.race_state;
  hudState.className = `state ${frame.race_state}`;

  renderDriverCards(frame);
  lastFrame = frame;

  const isSC = frame.race_state === 'SC' || frame.race_state === 'VSC';
  if (isSC) {
    scBanner.style.display = 'block';
    scBanner.textContent = frame.race_state === 'SC' ? 'SAFETY CAR' : 'VIRTUAL SAFETY CAR';
    scBanner.className = `sc-banner ${frame.race_state.toLowerCase()}`;
  } else {
    scBanner.style.display = 'none';
  }

  scrubber.max = Math.max(scrubber.max, engine.cursor);
  scrubber.value = engine.cursor;
}

async function tick() {
  if (!engine || !engine.playing) return;
  const speed = Math.max(1, Math.floor(parseFloat(speedInput.value || '1')));
  let frame = null;
  for (let i = 0; i < speed; i++) {
    frame = await engine.step();
  }
  renderFrame(frame);
  raf = requestAnimationFrame(tick);
}

playBtn.addEventListener('click', () => {
  if (!engine) return;
  engine.playing = true;
  tick();
});

pauseBtn.addEventListener('click', () => {
  if (!engine) return;
  engine.playing = false;
  if (raf) cancelAnimationFrame(raf);
});

loadBtn.addEventListener('click', loadRace);

eventSelect.addEventListener('change', () => {
  loadRace();
});

scrubber.addEventListener('input', () => {
  if (!engine) return;
  engine.setTimeIndex(parseInt(scrubber.value, 10));
  renderFrame(engine.currentFrame());
});

async function init() {
  const data = await fetchEvents();
  const events = data && data.events ? data.events : [];
  events.forEach(ev => {
    const opt = document.createElement('option');
    opt.value = ev; opt.textContent = ev;
    eventSelect.appendChild(opt);
  });
  if (eventSelect.options.length > 0) {
    eventSelect.selectedIndex = 0;
    await loadRace();
  } else {
    hudEvent.textContent = 'No events found';
  }
}

init();
