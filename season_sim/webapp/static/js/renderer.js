export function drawTrack(ctx, track, raceState = 'GREEN', camera = { x: 0, y: 0, zoom: 1 }) {
  if (!track || !track.ref_points) return;
  const pts = track.ref_points;
  const xs = pts.map(p => p[0]);
  const ys = pts.map(p => p[1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const pad = 24;
  const w = ctx.canvas.width;
  const h = ctx.canvas.height;

  const availW = w - pad * 2;
  const availH = h - pad * 2;
  const baseScale = Math.min(availW / (maxX - minX || 1), availH / (maxY - minY || 1));
  const scale = baseScale * camera.zoom;

  const trackScreenW = (maxX - minX) * scale;
  const trackScreenH = (maxY - minY) * scale;
  const offsetX = (w - trackScreenW) / 2 + camera.x;
  const offsetY = (h - trackScreenH) / 2 + camera.y;

  const toScreen = (p) => [
    offsetX + (p[0] - minX) * scale,
    offsetY + (maxY - p[1]) * scale,
  ];

  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = '#05060a';
  ctx.fillRect(0, 0, w, h);

  const stateColor = raceState === 'SC' ? '#ffd100' : raceState === 'VSC' ? '#7a4cff' : '#e5e7eb';
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Main dashed track outline (double line)
  ctx.strokeStyle = '#e5e7eb';
  ctx.lineWidth = 2.5;
  ctx.setLineDash([10, 8]);
  ctx.beginPath();
  pts.forEach((p, i) => {
    const [x, y] = toScreen(p);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  const shift = 3;
  ctx.beginPath();
  pts.forEach((p, i) => {
    const p0 = pts[i === 0 ? pts.length - 2 : i - 1];
    const p2 = pts[i === pts.length - 1 ? 1 : i + 1];
    const tx = p2[0] - p0[0];
    const ty = p2[1] - p0[1];
    const len = Math.hypot(tx, ty) || 1;
    const nx = -ty / len;
    const ny = tx / len;
    const shifted = [p[0] + nx * shift, p[1] + ny * shift];
    const [x, y] = toScreen(shifted);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.setLineDash([]);

  // DRS highlight segments (cyan)
  const s = track.s || [];
  const totalLen = track.total_length || (s.length ? s[s.length - 1] : 0);
  const drawHighlight = (start, end, color) => {
    if (!s.length) return;
    const seg = [];
    for (let i = 0; i < s.length; i++) {
      if (s[i] >= start && s[i] <= end) seg.push(pts[i]);
    }
    if (seg.length < 2) return;
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.setLineDash([]);
    ctx.beginPath();
    seg.forEach((p, i) => {
      const [x, y] = toScreen(p);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };

  if (track.drs_zones && Array.isArray(track.drs_zones) && track.drs_zones.length) {
    track.drs_zones.forEach((zone) => {
      if (zone.start_s == null || zone.end_s == null) return;
      drawHighlight(zone.start_s, zone.end_s, '#22d3ee');
    });
  } else if (totalLen) {
    drawHighlight(totalLen * 0.18, totalLen * 0.24, '#22d3ee');
    drawHighlight(totalLen * 0.55, totalLen * 0.61, '#22d3ee');
  }

  // Start/finish marker
  if (s.length) {
    let idx = 0;
    if (track.start_s != null && s.length) {
      let best = Infinity;
      for (let i = 0; i < s.length; i++) {
        const d = Math.abs(s[i] - track.start_s);
        if (d < best) { best = d; idx = i; }
      }
    }
    const p1 = pts[idx];
    const p2 = pts[Math.min(pts.length - 1, idx + 1)];
    const tx = p2[0] - p1[0];
    const ty = p2[1] - p1[1];
    const len = Math.hypot(tx, ty) || 1;
    const nx = -ty / len;
    const ny = tx / len;
    const m = 18;
    const a = [p1[0] - nx * m, p1[1] - ny * m];
    const b = [p1[0] + nx * m, p1[1] + ny * m];
    const [x1, y1] = toScreen(a);
    const [x2, y2] = toScreen(b);

    const steps = 10;
    for (let i = 0; i < steps; i++) {
      const t1 = i / steps;
      const t2 = (i + 1) / steps;
      const xa = x1 + (x2 - x1) * t1;
      const ya = y1 + (y2 - y1) * t1;
      const xb = x1 + (x2 - x1) * t2;
      const yb = y1 + (y2 - y1) * t2;
      ctx.strokeStyle = i % 2 === 0 ? '#ffffff' : '#0b0f14';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(xa, ya);
      ctx.lineTo(xb, yb);
      ctx.stroke();
    }

    ctx.fillStyle = '#e5e7eb';
    ctx.font = '12px Teko, sans-serif';
    ctx.fillText('START/FINISH', x1 + 6, y1 - 6);
  }

  return { minX, maxX, minY, maxY, scale, offsetX, offsetY };
}

function drawLabel(ctx, x, y, text) {
  ctx.font = '12px Rajdhani, sans-serif';
  const pad = 3;
  const width = ctx.measureText(text).width + pad * 2;
  ctx.fillStyle = 'rgba(5, 6, 10, 0.8)';
  ctx.fillRect(x, y - 10, width, 14);
  ctx.fillStyle = '#e5e7eb';
  ctx.fillText(text, x + pad, y);
}

export function drawCars(ctx, frame, transform, colorsByDriver, history = []) {
  if (!frame || !frame.drivers) return;
  const { minX, maxX, minY, maxY, scale, offsetX, offsetY } = transform;

  const dotSize = 10;

  if (history.length > 1) {
    ctx.globalAlpha = 0.3;
    history.forEach(f => {
      f.drivers.forEach(d => {
        const x = offsetX + (d.x - minX) * scale;
        const y = offsetY + (maxY - d.y) * scale;
        ctx.fillStyle = colorsByDriver[d.driver] || '#e10600';
        ctx.beginPath();
        ctx.arc(x, y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      });
    });
    ctx.globalAlpha = 1.0;
  }

  const trackLen = frame.track_length || frame.track_length_m || 5000;
  const byDist = [...frame.drivers].map(d => ({
    ...d,
    totalDist: d.total_distance != null
      ? d.total_distance
      : ((d.lap || 1) - 1) * trackLen + (d.s || 0)
  })).sort((a, b) => b.totalDist - a.totalDist);
  const positionMap = new Map();
  byDist.forEach((d, idx) => positionMap.set(d.driver, idx + 1));

  byDist.forEach(d => {
    const x = offsetX + (d.x - minX) * scale;
    const y = offsetY + (maxY - d.y) * scale;
    const color = colorsByDriver[d.driver] || '#e10600';
    const pos = positionMap.get(d.driver);

    ctx.fillStyle = color;
    ctx.globalAlpha = 0.25;
    ctx.beginPath();
    ctx.arc(x, y, dotSize + 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1.0;

    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, pos === 1 ? dotSize + 2 : dotSize, 0, Math.PI * 2);
    ctx.fill();

    ctx.strokeStyle = '#0b0f14';
    ctx.lineWidth = 2;
    ctx.stroke();

    drawLabel(ctx, x + dotSize + 4, y + 4, d.driver);

    if (d.in_pit) {
      drawLabel(ctx, x + dotSize + 4, y - 8, 'PIT');
    }
  });
}

export function updateLeaderboard(container, frame, sortMode = 'POS', colorsByDriver = {}) {
  if (!frame || !frame.drivers) return;

  if (!container.previousElementSibling || !container.previousElementSibling.classList.contains('lb-header')) {
    const h = document.createElement('div');
    h.className = 'lb-header';
    h.innerHTML = `<span>Pos</span><span>Driver</span><span>Gap</span>`;
    container.parentElement.insertBefore(h, container);
  }

  // CRITICAL FIX: Recalculate positions from actual track distance
  const trackLen = frame.track_length || frame.track_length_m || 5000;
  const driversWithDistance = frame.drivers.map(d => ({
    ...d,
    totalDistance: d.total_distance != null
      ? d.total_distance
      : ((d.lap || 1) - 1) * trackLen + (d.s || 0)
  }));
  
  const byDistance = [...driversWithDistance].sort((a, b) => b.totalDistance - a.totalDistance);
  
  const positionMap = new Map();
  byDistance.forEach((d, idx) => positionMap.set(d.driver, idx + 1));
  
  const correctedDrivers = driversWithDistance.map(d => ({
    ...d,
    position: positionMap.get(d.driver)
  }));
  
  let sorted = [...correctedDrivers];
  if (sortMode === 'GAP') {
    sorted.sort((a, b) => (b.gap_to_leader || 0) - (a.gap_to_leader || 0));
  } else {
    sorted.sort((a, b) => a.position - b.position);
  }

  container.innerHTML = '';
  sorted.forEach(r => {
    let gapStr = 'Leader';
    if (r.position !== 1) {
      const ahead = sorted.find(d => d.position === r.position - 1);
      if (ahead) {
        gapStr = `+${Math.abs(r.totalDistance - ahead.totalDistance).toFixed(0)}m`;
      } else if (r.gap_to_leader != null) {
        gapStr = `+${Math.round(r.gap_to_leader)}m`;
      }
    }
    const row = document.createElement('div');
    row.className = `row ${r.position === 1 ? 'leader' : ''} ${r.in_pit ? 'pit' : ''}`.trim();
    const color = colorsByDriver[r.driver] || '#e5e7eb';
    row.innerHTML = `
      <div class="lb-pos">${r.position}</div>
      <div class="lb-driver" style="color:${color}">${r.driver}${r.in_pit ? ' PIT' : ''}</div>
      <div class="lb-gap">${gapStr}</div>
    `;
    container.appendChild(row);
  });
}

export function drawGapChart(ctx) {
  ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
}
