import { fetchRaceMeta, fetchTrack } from './api.js';
import { RaceEngine } from './race_engine.js';
import { CarRenderer } from './car_renderer.js';

const state = {
    runs: [],
    runId: '',
    run: null,
    roundIndex: null,
    round: null,
    episodeIndex: null,
    episode: null,
    playback: {
        mode: 'solo',
        view: 'full',
        speed: 1,
        playing: false,
        currentTime: 0,
        duration: 0,
        replay: null,
        track: null,
        fieldMeta: null,
        fieldEngine: null,
        telemetryScene: null,
        fieldAvailable: false,
        fieldLoading: false,
        rafId: null,
        lastTickMs: 0,
        carRenderer: null,
        colors: { FER_AI: '#e8002d' },
        teams: { FER_AI: 'Ferrari' },
    },
};

const elements = {
    runSelect: document.getElementById('run-select'),
    refreshBtn: document.getElementById('refresh-btn'),
    runMeta: document.getElementById('run-meta'),
    bestRound: document.getElementById('best-round'),
    bestPoints: document.getElementById('best-points'),
    latestEpsilon: document.getElementById('latest-epsilon'),
    roundCount: document.getElementById('round-count'),
    pointsChart: document.getElementById('points-chart'),
    positionChart: document.getElementById('position-chart'),
    rewardChart: document.getElementById('reward-chart'),
    pointsCurrent: document.getElementById('points-current'),
    positionCurrent: document.getElementById('position-current'),
    rewardCurrent: document.getElementById('reward-current'),
    roundTableBody: document.getElementById('round-table-body'),
    selectedRoundBadge: document.getElementById('selected-round-badge'),
    roundPoints: document.getElementById('round-points'),
    roundPosition: document.getElementById('round-position'),
    roundTransitions: document.getElementById('round-transitions'),
    roundIters: document.getElementById('round-iters'),
    bellmanChart: document.getElementById('bellman-chart'),
    qabsChart: document.getElementById('qabs-chart'),
    bellmanCurrent: document.getElementById('bellman-current'),
    qabsCurrent: document.getElementById('qabs-current'),
    playbackCanvas: document.getElementById('playback-canvas'),
    playbackToggle: document.getElementById('playback-toggle'),
    playbackScrubber: document.getElementById('playback-scrubber'),
    playbackTimeCurrent: document.getElementById('playback-time-current'),
    playbackTimeTotal: document.getElementById('playback-time-total'),
    playbackMode: document.getElementById('playback-mode'),
    playbackView: document.getElementById('playback-view'),
    playbackSpeed: document.getElementById('playback-speed'),
    metricSpeed: document.getElementById('metric-speed'),
    metricRaceKm: document.getElementById('metric-race-km'),
    metricTrackKm: document.getElementById('metric-track-km'),
    metricLap: document.getElementById('metric-lap'),
    metricCompound: document.getElementById('metric-compound'),
    metricState: document.getElementById('metric-state'),
    metricPosition: document.getElementById('metric-position'),
    metricGapAhead: document.getElementById('metric-gap-ahead'),
    neighborsList: document.getElementById('neighbors-list'),
    episodeSelect: document.getElementById('episode-select'),
    episodeLaps: document.getElementById('episode-laps'),
    episodePits: document.getElementById('episode-pits'),
    episodeAvgLap: document.getElementById('episode-avg-lap'),
    episodeResult: document.getElementById('episode-result'),
    episodeStrip: document.getElementById('episode-strip'),
    episodeTableBody: document.getElementById('episode-table-body'),
    toast: document.getElementById('toast'),
};

function escapeHtml(value) {
    return String(value ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#39;');
}

function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
}

function lerp(a, b, t) {
    return a + (b - a) * t;
}

function formatNumber(value, digits = 2) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    return Number(value).toFixed(digits);
}

function formatPosition(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    const numeric = Number(value);
    const display = Number.isInteger(numeric) ? String(numeric) : numeric.toFixed(1);
    return `P${display}`;
}

function formatTime(seconds) {
    if (seconds === null || seconds === undefined || Number.isNaN(Number(seconds))) {
        return '-';
    }
    const total = Number(seconds);
    const mins = Math.floor(total / 60);
    const secs = total - mins * 60;
    return `${mins}:${secs.toFixed(3).padStart(6, '0')}`;
}

function formatKm(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    return `${Number(value).toFixed(2)} km`;
}

function formatSpeed(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    return `${Math.round(Number(value))} km/h`;
}

function formatGapMeters(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    return `${Math.round(Number(value))} m`;
}

function formatRelativeGapMeters(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
        return '-';
    }
    const numeric = Number(value);
    if (Math.abs(numeric) < 0.5) {
        return '0 m';
    }
    return `${numeric > 0 ? '+' : '-'}${Math.abs(Math.round(numeric))} m`;
}

function showToast(message, variant = '') {
    if (!elements.toast) {
        return;
    }
    elements.toast.textContent = message;
    elements.toast.className = `toast show ${variant}`.trim();
    window.clearTimeout(showToast.timerId);
    showToast.timerId = window.setTimeout(() => {
        elements.toast.classList.remove('show');
    }, 2200);
}

async function fetchJson(url) {
    const response = await fetch(url);
    const payload = await response.json();
    if (!response.ok) {
        throw new Error(payload.error || `Request failed: ${response.status}`);
    }
    return payload;
}

function renderEmptyState(message) {
    elements.runMeta.textContent = message;
    elements.roundTableBody.innerHTML = `<tr><td colspan="7" class="muted">${escapeHtml(message)}</td></tr>`;
    elements.pointsChart.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.positionChart.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.rewardChart.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.bellmanChart.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.qabsChart.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.episodeStrip.innerHTML = `<div class="chart-empty">${escapeHtml(message)}</div>`;
    elements.episodeTableBody.innerHTML = '';
    renderPlaybackEmpty(message);
}

function buildLineChart(series, options = {}) {
    if (!Array.isArray(series) || series.length === 0) {
        return '<div class="chart-empty">No data</div>';
    }

    const width = 420;
    const height = 180;
    const padLeft = 20;
    const padRight = 12;
    const padTop = 14;
    const padBottom = 24;
    const numericValues = series
        .map((point) => (point.y === null || point.y === undefined || point.y === '' ? Number.NaN : Number(point.y)))
        .filter((value) => Number.isFinite(value));

    if (!numericValues.length) {
        return '<div class="chart-empty">No data</div>';
    }

    let min = Math.min(...numericValues);
    let max = Math.max(...numericValues);
    if (options.preferZero && min > 0) {
        min = 0;
    }
    if (min === max) {
        max = min + 1;
    }

    const innerWidth = width - padLeft - padRight;
    const innerHeight = height - padTop - padBottom;
    const range = max - min;
    const activeX = options.activeX;

    const points = series.map((point, index) => {
        const x = padLeft + (innerWidth * index) / Math.max(series.length - 1, 1);
        const rawValue = point.y === null || point.y === undefined || point.y === '' ? Number.NaN : Number(point.y);
        let norm = Number.isFinite(rawValue) ? (rawValue - min) / range : 0;
        norm = options.invert ? 1 - norm : norm;
        const y = padTop + (1 - norm) * innerHeight;
        return { x, y, raw: rawValue, label: point.label, key: point.key };
    });
    const validPoints = points.filter((point) => Number.isFinite(point.raw));
    if (!validPoints.length) {
        return '<div class="chart-empty">No data</div>';
    }

    const linePoints = validPoints.map((point) => `${point.x.toFixed(2)},${point.y.toFixed(2)}`).join(' ');
    const areaPoints = `${validPoints[0].x.toFixed(2)},${height - padBottom} ${linePoints} ${validPoints[validPoints.length - 1].x.toFixed(2)},${height - padBottom}`;
    const lineColor = options.color || '#00d4ff';
    const dots = validPoints.map((point) => {
        const isActive = point.key === activeX;
        return `<circle class="chart-dot${isActive ? ' active' : ''}" cx="${point.x.toFixed(2)}" cy="${point.y.toFixed(2)}" r="${isActive ? 5 : 3.5}" fill="${lineColor}"></circle>`;
    }).join('');

    const gridLines = [0, 0.5, 1].map((step) => {
        const y = padTop + innerHeight * step;
        return `<line class="chart-grid-line" x1="${padLeft}" x2="${width - padRight}" y1="${y}" y2="${y}"></line>`;
    }).join('');

    const minLabel = options.labelFormatter ? options.labelFormatter(min) : formatNumber(min);
    const maxLabel = options.labelFormatter ? options.labelFormatter(max) : formatNumber(max);
    const firstLabel = series[0].label ?? '';
    const lastLabel = series[series.length - 1].label ?? '';

    return `
        <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(options.title || 'chart')}">
            ${gridLines}
            <polygon class="chart-area" points="${areaPoints}" fill="${lineColor}"></polygon>
            <polyline class="chart-line" points="${linePoints}" stroke="${lineColor}"></polyline>
            ${dots}
            <text class="chart-axis-label" x="${padLeft}" y="${height - 6}">${escapeHtml(String(firstLabel))}</text>
            <text class="chart-axis-label" x="${width - padRight}" y="${height - 6}" text-anchor="end">${escapeHtml(String(lastLabel))}</text>
            <text class="chart-axis-label" x="${padLeft}" y="${padTop - 2}">${escapeHtml(String(maxLabel))}</text>
            <text class="chart-axis-label" x="${padLeft}" y="${height - padBottom + 12}">${escapeHtml(String(minLabel))}</text>
        </svg>
    `;
}

function compoundClass(compound) {
    const normalized = String(compound || '').trim().toLowerCase();
    if (normalized === 'soft') {
        return 'compound-soft';
    }
    if (normalized === 'medium') {
        return 'compound-medium';
    }
    if (normalized === 'hard') {
        return 'compound-hard';
    }
    return 'compound-unknown';
}

function normalizeReplayPayload(payload) {
    const t = Array.isArray(payload?.t) ? payload.t.map((value) => Number(value)) : [];
    const s = Array.isArray(payload?.s) ? payload.s.map((value) => Number(value)) : [];
    const lap = Array.isArray(payload?.lap) ? payload.lap.map((value) => Number(value)) : [];
    const stateSeries = Array.isArray(payload?.state) ? payload.state.map((value) => String(value || 'GREEN')) : [];
    let progress = Array.isArray(payload?.progress) ? payload.progress.map((value) => Number(value)) : [];
    let trackLength = Number(payload?.track_length_m || 0);
    const lapProgress = [];

    if (t.length) {
        const lapStarts = new Map();
        const lapEnds = new Map();
        t.forEach((timeValue, index) => {
            const lapValue = Number(lap[index] || 1);
            if (!lapStarts.has(lapValue)) {
                lapStarts.set(lapValue, timeValue);
            }
            lapEnds.set(lapValue, timeValue);
        });
        t.forEach((timeValue, index) => {
            const lapValue = Number(lap[index] || 1);
            const lapStart = Number(lapStarts.get(lapValue) || 0);
            const lapEnd = Number(lapEnds.get(lapValue) || lapStart);
            const frac = lapEnd > lapStart ? clamp((timeValue - lapStart) / (lapEnd - lapStart), 0, 1) : 0;
            lapProgress.push((lapValue - 1) + frac);
        });
    }

    const hasNativeProgress = progress.length === t.length && trackLength > 0;
    if (!hasNativeProgress) {
        progress = [];
    }

    const compounds = {};
    if (payload?.compound_by_lap && typeof payload.compound_by_lap === 'object') {
        Object.entries(payload.compound_by_lap).forEach(([lapKey, value]) => {
            const lapNumber = Number(lapKey);
            if (!Number.isNaN(lapNumber)) {
                compounds[lapNumber] = String(value);
            }
        });
    }

    return {
        ...payload,
        t,
        s,
        lap,
        state: stateSeries,
        progress,
        track_length_m: trackLength,
        has_native_progress: hasNativeProgress,
        lap_progress_units: lapProgress,
        compound_by_lap: compounds,
        pit_laps: Array.isArray(payload?.pit_laps) ? payload.pit_laps.map((value) => Number(value)) : [],
        duration: t.length ? Number(t[t.length - 1]) : 0,
    };
}

function findSegmentIndex(times, target) {
    if (!Array.isArray(times) || times.length <= 1) {
        return 0;
    }
    if (target <= times[0]) {
        return 0;
    }
    if (target >= times[times.length - 1]) {
        return Math.max(0, times.length - 2);
    }

    let low = 0;
    let high = times.length - 1;
    while (low <= high) {
        const mid = Math.floor((low + high) / 2);
        if (times[mid] <= target && target < times[mid + 1]) {
            return mid;
        }
        if (times[mid] < target) {
            low = mid + 1;
        } else {
            high = mid - 1;
        }
    }
    return Math.max(0, low - 1);
}

function interpolateReplaySnapshot(replay, targetTime) {
    if (!replay || !replay.t.length) {
        return null;
    }

    const times = replay.t;
    const idx = findSegmentIndex(times, targetTime);
    const nextIdx = Math.min(idx + 1, times.length - 1);
    const t0 = Number(times[idx] || 0);
    const t1 = Number(times[nextIdx] || t0);
    const alpha = t1 > t0 ? clamp((targetTime - t0) / (t1 - t0), 0, 1) : 0;

    const fallbackTrackLength = Number(state.playback.track?.total_length || replay.track_length_m || 0);
    const progress0 = replay.has_native_progress
        ? Number(replay.progress[idx] || 0)
        : Number(replay.lap_progress_units[idx] || 0) * fallbackTrackLength;
    const progress1 = replay.has_native_progress
        ? Number(replay.progress[nextIdx] || progress0)
        : Number(replay.lap_progress_units[nextIdx] || replay.lap_progress_units[idx] || 0) * fallbackTrackLength;
    const s0 = replay.has_native_progress
        ? Number(replay.s[idx] || 0)
        : progress0 % Math.max(fallbackTrackLength, 1);
    const s1 = replay.has_native_progress
        ? Number(replay.s[nextIdx] || s0)
        : progress1 % Math.max(fallbackTrackLength, 1);
    const speedKph = t1 > t0 ? ((progress1 - progress0) / (t1 - t0)) * 3.6 : 0;
    const totalDistance = lerp(progress0, progress1, alpha);
    const trackS = lerp(s0, s1, alpha);
    const lapValue = fallbackTrackLength > 0
        ? clamp(Math.floor(totalDistance / fallbackTrackLength) + 1, 1, Math.max(...replay.lap, 1))
        : Number(replay.lap[idx] || 1);

    return {
        time: targetTime,
        s: trackS,
        progress: totalDistance,
        total_distance: totalDistance,
        lap: lapValue,
        state: String(replay.state[idx] || 'GREEN'),
        compound: replay.compound_by_lap[lapValue] || replay.compound_by_lap[Math.round(lapValue)] || 'UNKNOWN',
        speed_kph: speedKph,
    };
}

function sToXY(track, sValue) {
    const sArr = Array.isArray(track?.s) ? track.s : [];
    const refPoints = Array.isArray(track?.ref_points) ? track.ref_points : [];
    if (!sArr.length || !refPoints.length) {
        return [0, 0];
    }

    const totalLength = Number(track?.total_length || sArr[sArr.length - 1] || 1);
    let normalized = Number(sValue || 0);
    if (totalLength > 0) {
        normalized %= totalLength;
        if (normalized < 0) {
            normalized += totalLength;
        }
    }

    const idx = findSegmentIndex(sArr, normalized);
    const nextIdx = Math.min(idx + 1, sArr.length - 1);
    const s0 = Number(sArr[idx] || 0);
    const s1 = Number(sArr[nextIdx] || s0);
    const alpha = s1 > s0 ? clamp((normalized - s0) / (s1 - s0), 0, 1) : 0;
    const p0 = refPoints[idx] || [0, 0];
    const p1 = refPoints[nextIdx] || p0;
    return [
        lerp(Number(p0[0] || 0), Number(p1[0] || p0[0] || 0), alpha),
        lerp(Number(p0[1] || 0), Number(p1[1] || p0[1] || 0), alpha),
    ];
}

function getPlaybackCanvasScene() {
    if (!elements.playbackCanvas) {
        return null;
    }
    const canvas = elements.playbackCanvas;
    const parent = canvas.parentElement;
    const rect = parent?.getBoundingClientRect();
    const width = Math.max(1, Math.round(rect?.width || canvas.clientWidth || 1));
    const height = Math.max(1, Math.round(rect?.height || canvas.clientHeight || 1));
    const dpr = window.devicePixelRatio || 1;
    const targetWidth = Math.max(1, Math.round(width * dpr));
    const targetHeight = Math.max(1, Math.round(height * dpr));
    if (canvas.width !== targetWidth || canvas.height !== targetHeight) {
        canvas.width = targetWidth;
        canvas.height = targetHeight;
    }
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
    return { canvas, ctx, width, height };
}

function orientPlaybackPoint(point, rotate) {
    const x = Number(point?.[0] || 0);
    const y = Number(point?.[1] || 0);
    return rotate ? [y, -x] : [x, y];
}

function buildPlaybackTransform(track, width, height, options = {}) {
    const refPoints = Array.isArray(track?.ref_points) ? track.ref_points : [];
    if (!refPoints.length) {
        return null;
    }

    const rawXs = refPoints.map((point) => Number(point[0] || 0));
    const rawYs = refPoints.map((point) => Number(point[1] || 0));
    const rawSpanX = Math.max(...rawXs) - Math.min(...rawXs);
    const rawSpanY = Math.max(...rawYs) - Math.min(...rawYs);
    const rotate = rawSpanY > rawSpanX * 1.25;
    const orientedPoints = refPoints.map((point) => orientPlaybackPoint(point, rotate));

    const xs = orientedPoints.map((point) => point[0]);
    const ys = orientedPoints.map((point) => point[1]);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 16;
    const spanX = Math.max(maxX - minX, 1);
    const spanY = Math.max(maxY - minY, 1);
    const usableWidth = Math.max(width - pad * 2, 1);
    const usableHeight = Math.max(height - pad * 2, 1);
    const baseScale = Math.min(usableWidth / spanX, usableHeight / spanY);
    const viewMode = options.viewMode || 'full';
    const focusPoint = Array.isArray(options.focusPoint) ? options.focusPoint : null;
    const focus = focusPoint ? orientPlaybackPoint(focusPoint, rotate) : null;
    const zoomMultiplier = viewMode === 'follow' ? 2.85 : 1;
    const scale = baseScale * zoomMultiplier;
    let offsetX = (width - spanX * scale) / 2;
    let offsetY = (height - spanY * scale) / 2;

    if (viewMode === 'follow' && focus) {
        offsetX = width * 0.5 - (focus[0] - minX) * scale;
        offsetY = height * 0.5 - (maxY - focus[1]) * scale;
    }

    return {
        minX,
        maxY,
        baseScale,
        scale,
        offsetX,
        offsetY,
        width,
        height,
        rotate,
        viewMode,
    };
}

function worldToPlaybackScreen(point, transform) {
    if (!transform) {
        return [0, 0];
    }
    const [orientedX, orientedY] = orientPlaybackPoint(point, transform.rotate);
    return [
        transform.offsetX + (orientedX - transform.minX) * transform.scale,
        transform.offsetY + (transform.maxY - orientedY) * transform.scale,
    ];
}

function drawPlaybackBackdrop(ctx, width, height, raceState = 'GREEN') {
    const gradient = ctx.createRadialGradient(width * 0.5, height * 0.5, 0, width * 0.5, height * 0.5, Math.max(width, height) * 0.75);
    gradient.addColorStop(0, '#10161c');
    gradient.addColorStop(0.6, '#091017');
    gradient.addColorStop(1, '#05070a');
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);

    ctx.save();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
    ctx.lineWidth = 1;
    for (let x = 0; x <= width; x += 40) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
        ctx.stroke();
    }
    for (let y = 0; y <= height; y += 40) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
    }
    ctx.restore();

    if (raceState === 'SC' || raceState === 'VSC') {
        ctx.save();
        ctx.fillStyle = raceState === 'SC' ? 'rgba(255, 209, 0, 0.14)' : 'rgba(0, 212, 255, 0.12)';
        ctx.fillRect(0, 0, width, height);
        ctx.fillStyle = raceState === 'SC' ? '#ffd100' : '#00d4ff';
        ctx.font = "700 12px 'Titillium Web', sans-serif";
        ctx.textAlign = 'right';
        ctx.textBaseline = 'top';
        ctx.fillText(raceState, width - 16, 14);
        ctx.restore();
    }
}

function drawPlaybackTrack(ctx, track, transform) {
    const refPoints = Array.isArray(track?.ref_points) ? track.ref_points : [];
    if (!refPoints.length || !transform) {
        return;
    }

    const screenPoints = refPoints.map((point) => worldToPlaybackScreen(point, transform));
    const buildPath = () => {
        ctx.beginPath();
        screenPoints.forEach(([x, y], index) => {
            if (index === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
        });
        ctx.closePath();
    };

    ctx.save();
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    ctx.strokeStyle = 'rgba(0, 0, 0, 0.45)';
    ctx.lineWidth = 34;
    ctx.shadowColor = 'rgba(0, 0, 0, 0.45)';
    ctx.shadowBlur = 18;
    buildPath();
    ctx.stroke();

    ctx.shadowBlur = 0;
    ctx.strokeStyle = '#2a3138';
    ctx.lineWidth = 24;
    buildPath();
    ctx.stroke();

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.18)';
    ctx.lineWidth = 2;
    ctx.setLineDash([12, 16]);
    buildPath();
    ctx.stroke();
    ctx.setLineDash([]);

    const start = screenPoints[0];
    const next = screenPoints[1] || start;
    const tangentX = next[0] - start[0];
    const tangentY = next[1] - start[1];
    const tangentLen = Math.max(Math.hypot(tangentX, tangentY), 1);
    const normalX = (-tangentY / tangentLen) * 16;
    const normalY = (tangentX / tangentLen) * 16;
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(start[0] - normalX, start[1] - normalY);
    ctx.lineTo(start[0] + normalX, start[1] + normalY);
    ctx.stroke();

    ctx.fillStyle = 'rgba(255, 255, 255, 0.92)';
    ctx.font = "700 11px 'Titillium Web', sans-serif";
    ctx.textAlign = 'left';
    ctx.textBaseline = 'bottom';
    ctx.fillText('START', start[0] + 10, start[1] - 10);
    ctx.restore();
}

function drawPlaybackPlaceholder(message) {
    const scene = getPlaybackCanvasScene();
    if (!scene) {
        return;
    }
    const { ctx, width, height } = scene;
    drawPlaybackBackdrop(ctx, width, height, 'GREEN');
    ctx.save();
    ctx.fillStyle = 'rgba(255, 255, 255, 0.76)';
    ctx.font = "600 15px 'Titillium Web', sans-serif";
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(String(message || 'Waiting for playback'), width / 2, height / 2);
    ctx.restore();
}

function renderRunSummary() {
    const summary = state.run?.summary;
    if (!summary) {
        return;
    }

    const bestPoints = summary.best_row?.mean_points;
    const latestEpsilon = summary.latest_row?.epsilon;
    elements.bestRound.textContent = summary.best_round ?? '-';
    elements.bestPoints.textContent = formatNumber(bestPoints, 1);
    elements.latestEpsilon.textContent = formatNumber(latestEpsilon, 3);
    elements.roundCount.textContent = summary.rounds ?? '-';
    elements.runMeta.textContent = `${summary.event || summary.id} | seed ${summary.seed ?? '-'} | ${summary.rounds ?? 0} rounds`;
}

function renderRunCharts() {
    const rounds = state.run?.rounds || [];
    const activeRound = state.roundIndex;
    const pointsSeries = rounds.map((row) => ({
        x: row.round,
        y: row.mean_points,
        label: `R${row.round}`,
        key: row.round,
    }));
    const positionSeries = rounds.map((row) => ({
        x: row.round,
        y: row.mean_position,
        label: `R${row.round}`,
        key: row.round,
    }));
    const rewardSeries = rounds.map((row) => ({
        x: row.round,
        y: row.mean_reward,
        label: `R${row.round}`,
        key: row.round,
    }));

    elements.pointsChart.innerHTML = buildLineChart(pointsSeries, {
        title: 'mean points',
        color: '#00e676',
        activeX: activeRound,
        preferZero: true,
        labelFormatter: (value) => formatNumber(value, 1),
    });
    elements.positionChart.innerHTML = buildLineChart(positionSeries, {
        title: 'mean position',
        color: '#ff8000',
        activeX: activeRound,
        invert: true,
        labelFormatter: (value) => `P${formatNumber(value, 1)}`,
    });
    elements.rewardChart.innerHTML = buildLineChart(rewardSeries, {
        title: 'mean reward',
        color: '#e10600',
        activeX: activeRound,
        labelFormatter: (value) => formatNumber(value, 1),
    });

    const currentRound = rounds.find((row) => row.round === activeRound) || rounds[rounds.length - 1];
    elements.pointsCurrent.textContent = currentRound ? formatNumber(currentRound.mean_points, 1) : '-';
    elements.positionCurrent.textContent = currentRound ? formatPosition(currentRound.mean_position) : '-';
    elements.rewardCurrent.textContent = currentRound ? formatNumber(currentRound.mean_reward, 1) : '-';
}

function renderRoundTable() {
    const rounds = state.run?.rounds || [];
    if (!rounds.length) {
        elements.roundTableBody.innerHTML = `<tr><td colspan="7" class="muted">No saved rounds for this run.</td></tr>`;
        return;
    }

    elements.roundTableBody.innerHTML = rounds.map((row) => `
        <tr data-round="${row.round}" class="${row.round === state.roundIndex ? 'is-selected' : ''} ${row.is_best ? 'is-best' : ''}">
            <td class="mono">R${row.round}</td>
            <td class="mono">${formatNumber(row.epsilon, 3)}</td>
            <td>${formatNumber(row.mean_points, 1)}</td>
            <td>${formatPosition(row.mean_position)}</td>
            <td>${formatNumber(row.mean_reward, 1)}</td>
            <td class="mono">${formatTime(row.mean_total_time_s)}</td>
            <td class="mono">${row.episode_count ?? 0}</td>
        </tr>
    `).join('');

    elements.roundTableBody.querySelectorAll('tr[data-round]').forEach((rowEl) => {
        rowEl.addEventListener('click', () => {
            const round = Number(rowEl.dataset.round);
            if (!Number.isNaN(round)) {
                loadRound(round).catch((error) => showToast(error.message, 'toast-sc'));
            }
        });
    });
}

function renderRoundDetail() {
    const summary = state.round?.summary;
    if (!summary) {
        elements.selectedRoundBadge.textContent = 'No round selected';
        return;
    }

    elements.selectedRoundBadge.textContent = `Round ${state.roundIndex}`;
    elements.roundPoints.textContent = formatNumber(summary.mean_points, 1);
    elements.roundPosition.textContent = formatPosition(summary.mean_position);
    elements.roundTransitions.textContent = summary.transitions ?? '-';
    elements.roundIters.textContent = summary.fqi_iters ?? '-';

    const iterations = state.round.train_iterations || [];
    const bellmanSeries = iterations.map((row) => ({
        x: row.iter,
        y: row.bellman_mse,
        label: row.iter,
        key: row.iter,
    }));
    const qabsSeries = iterations.map((row) => ({
        x: row.iter,
        y: row.q_abs_mean,
        label: row.iter,
        key: row.iter,
    }));

    elements.bellmanChart.innerHTML = buildLineChart(bellmanSeries, {
        title: 'bellman mse',
        color: '#ffd100',
        activeX: iterations.length ? iterations[iterations.length - 1].iter : null,
        preferZero: true,
        labelFormatter: (value) => formatNumber(value, 3),
    });
    elements.qabsChart.innerHTML = buildLineChart(qabsSeries, {
        title: 'q abs mean',
        color: '#00d4ff',
        activeX: iterations.length ? iterations[iterations.length - 1].iter : null,
        preferZero: true,
        labelFormatter: (value) => formatNumber(value, 3),
    });

    const lastIter = iterations[iterations.length - 1];
    elements.bellmanCurrent.textContent = lastIter ? formatNumber(lastIter.bellman_mse, 4) : '-';
    elements.qabsCurrent.textContent = lastIter ? formatNumber(lastIter.q_abs_mean, 4) : '-';
}

function renderEpisodeOptions() {
    const episodes = state.round?.available_episodes || [];
    elements.episodeSelect.innerHTML = '';

    if (!episodes.length) {
        const option = document.createElement('option');
        option.textContent = 'No episodes';
        option.value = '';
        elements.episodeSelect.appendChild(option);
        return;
    }

    episodes.forEach((episode) => {
        const option = document.createElement('option');
        option.value = String(episode);
        option.textContent = `Episode ${episode}`;
        if (episode === state.episodeIndex) {
            option.selected = true;
        }
        elements.episodeSelect.appendChild(option);
    });
}

function renderEpisode() {
    const payload = state.episode;
    const summary = payload?.summary;
    const lapTrace = payload?.lap_trace || [];

    if (!summary || !lapTrace.length) {
        elements.episodeLaps.textContent = '-';
        elements.episodePits.textContent = '-';
        elements.episodeAvgLap.textContent = '-';
        elements.episodeResult.textContent = '-';
        elements.episodeStrip.innerHTML = '<div class="chart-empty">No episode loaded</div>';
        elements.episodeTableBody.innerHTML = '';
        return;
    }

    const metrics = summary.episode_metrics || {};
    elements.episodeLaps.textContent = summary.total_laps ?? '-';
    elements.episodePits.textContent = summary.pit_count ?? '-';
    elements.episodeAvgLap.textContent = formatNumber(summary.avg_lap_time_s, 3);
    elements.episodeResult.textContent = metrics.position ? `${formatPosition(metrics.position)} | ${formatNumber(metrics.points, 1)} pts` : 'No eval result';

    elements.episodeStrip.innerHTML = lapTrace.map((row) => {
        const compound = row.compound_after_action || row.compound_before_lap || 'UNKNOWN';
        const raceState = String(row.race_state || '').toLowerCase();
        const title = [
            `Lap ${row.lap}`,
            `${compound}`,
            `${row.race_state}`,
            `${row.pit_stop ? 'Pit stop' : 'No pit'}`,
            `Lap time ${formatNumber(row.lap_time_s, 3)}s`,
        ].join(' | ');
        return `
            <div class="lap-chip ${compoundClass(compound)} state-${escapeHtml(raceState)} ${row.pit_stop ? 'pit' : ''}" title="${escapeHtml(title)}">
                <span>${escapeHtml(row.lap)}</span>
            </div>
        `;
    }).join('');

    elements.episodeTableBody.innerHTML = lapTrace.map((row) => {
        const action = row.action || {};
        const compound = row.compound_after_action || row.compound_before_lap || 'UNKNOWN';
        const actionText = `${action.pace_label || 'unknown'}${row.pit_stop ? ' / pit' : ''} -> ${action.compound_target || compound}`;
        return `
            <tr>
                <td class="mono">${escapeHtml(row.lap)}</td>
                <td>${escapeHtml(row.race_state)}</td>
                <td><code>${escapeHtml(actionText)}</code></td>
                <td>${escapeHtml(compound)}</td>
                <td>${row.pit_stop ? '<span class="badge badge-yellow">PIT</span>' : '<span class="muted">-</span>'}</td>
                <td class="mono">${formatNumber(row.lap_time_s, 3)}</td>
                <td class="mono">${formatTime(row.cumulative_time_s)}</td>
            </tr>
        `;
    }).join('');
}

function initializePlayback() {
    if (!elements.playbackCanvas || state.playback.carRenderer) {
        return;
    }
    state.playback.carRenderer = new CarRenderer();
    state.playback.carRenderer.setDriverColors(state.playback.colors);
    state.playback.carRenderer.setDriverTeams(state.playback.teams);
}

function updatePlaybackControls() {
    if (elements.playbackToggle) {
        elements.playbackToggle.textContent = state.playback.playing ? 'Pause' : 'Play';
    }

    elements.playbackMode?.querySelectorAll('[data-mode]').forEach((button) => {
        button.classList.toggle('is-active', button.dataset.mode === state.playback.mode);
    });
    elements.playbackView?.querySelectorAll('[data-view]').forEach((button) => {
        button.classList.toggle('is-active', button.dataset.view === state.playback.view);
    });
    elements.playbackSpeed?.querySelectorAll('[data-speed]').forEach((button) => {
        button.classList.toggle('is-active', Number(button.dataset.speed) === state.playback.speed);
    });
}

function updatePlaybackTimeline() {
    elements.playbackTimeCurrent.textContent = formatTime(state.playback.currentTime);
    elements.playbackTimeTotal.textContent = formatTime(state.playback.duration);
    elements.playbackScrubber.max = String(state.playback.duration || 0);
    elements.playbackScrubber.step = '0.1';
    elements.playbackScrubber.value = String(state.playback.currentTime || 0);
}

function renderPlaybackEmpty(message) {
    drawPlaybackPlaceholder(message);
    if (elements.neighborsList) {
        elements.neighborsList.innerHTML = `<div class="muted">${escapeHtml(message)}</div>`;
    }
    [
        elements.metricSpeed,
        elements.metricRaceKm,
        elements.metricTrackKm,
        elements.metricLap,
        elements.metricCompound,
        elements.metricState,
        elements.metricPosition,
        elements.metricGapAhead,
    ].forEach((node) => {
        if (node) {
            node.textContent = '-';
        }
    });
    updatePlaybackTimeline();
}

function stopPlayback() {
    state.playback.playing = false;
    state.playback.lastTickMs = 0;
    if (state.playback.rafId) {
        cancelAnimationFrame(state.playback.rafId);
        state.playback.rafId = null;
    }
    updatePlaybackControls();
}

function setPlaybackMode(mode) {
    if (mode === 'field' && !state.playback.fieldAvailable) {
        state.playback.mode = 'solo';
        showToast('Field frames are not available for this event yet.', 'toast-sc');
    } else {
        state.playback.mode = mode;
    }
    updatePlaybackControls();
    renderPlayback();
}

function setPlaybackSpeed(speed) {
    state.playback.speed = speed;
    updatePlaybackControls();
}

function setPlaybackView(view) {
    state.playback.view = view === 'follow' ? 'follow' : 'full';
    updatePlaybackControls();
    renderPlayback();
}

function buildFieldDriverMaps(meta) {
    const colors = { FER_AI: '#e8002d' };
    const teams = { FER_AI: 'Ferrari' };
    (meta?.drivers || []).forEach((driver) => {
        colors[driver.abbr] = driver.color;
        teams[driver.abbr] = driver.team;
    });
    state.playback.colors = colors;
    state.playback.teams = teams;
    state.playback.carRenderer?.setDriverColors(colors);
    state.playback.carRenderer?.setDriverTeams(teams);
}

async function loadTelemetryFallbackScene(eventName) {
    const payload = await fetchJson(`/api/fer_ai/fallback_scene?event=${encodeURIComponent(eventName)}`);
    state.playback.telemetryScene = payload;
    state.playback.track = payload.track;

    const colors = { FER_AI: '#e8002d' };
    const teams = { FER_AI: 'Ferrari' };
    (payload.driver_meta || []).forEach((driver) => {
        colors[driver.abbr] = driver.color;
        teams[driver.abbr] = driver.team;
    });
    state.playback.colors = colors;
    state.playback.teams = teams;
    state.playback.carRenderer?.setDriverColors(colors);
    state.playback.carRenderer?.setDriverTeams(teams);
    state.playback.fieldAvailable = Array.isArray(payload.field_drivers) && payload.field_drivers.length > 0;
}

async function loadFieldAssetsForReplay(replay) {
    state.playback.fieldMeta = null;
    state.playback.fieldEngine = null;
    state.playback.telemetryScene = null;
    state.playback.fieldAvailable = false;
    const eventSlug = replay?.event_slug;
    if (!eventSlug) {
        return;
    }

    try {
        const meta = await fetchRaceMeta(eventSlug);
        const engine = new RaceEngine(eventSlug, meta.fps || 10);
        engine.setMeta(meta);
        await engine.prime();
        state.playback.fieldMeta = meta;
        state.playback.fieldEngine = engine;
        state.playback.fieldAvailable = true;
        buildFieldDriverMaps(meta);
    } catch (error) {
        console.warn('Field assets unavailable:', error);
        try {
            await loadTelemetryFallbackScene(replay.event || eventSlug);
        } catch (fallbackError) {
            state.playback.fieldAvailable = false;
            buildFieldDriverMaps(null);
            console.warn('Telemetry fallback unavailable:', fallbackError);
        }
    }
}

async function loadPlaybackAssets() {
    initializePlayback();
    stopPlayback();
    renderPlaybackEmpty('Loading playback...');

    if (!state.runId || state.roundIndex === null || state.episodeIndex === null) {
        return;
    }

    const replayPayload = await fetchJson(
        `/api/fer_ai/replay?run=${encodeURIComponent(state.runId)}&round=${state.roundIndex}&episode=${state.episodeIndex}`
    );
    const replay = normalizeReplayPayload(replayPayload);
    state.playback.replay = replay;
    state.playback.duration = replay.duration || 0;
    state.playback.currentTime = 0;
    updatePlaybackTimeline();

    try {
        const track = await fetchTrack(replay.event_slug || replay.event || '');
        state.playback.track = track;
    } catch (error) {
        console.warn('Track unavailable, using telemetry fallback if possible:', error);
        state.playback.track = null;
    }
    buildFieldDriverMaps(null);
    await loadFieldAssetsForReplay(replay);

    if (state.playback.mode === 'field' && !state.playback.fieldAvailable) {
        state.playback.mode = 'solo';
    }
    updatePlaybackControls();
    renderPlayback();
}

async function ensureFieldCoverage(targetTime) {
    const engine = state.playback.fieldEngine;
    if (!engine || state.playback.fieldLoading) {
        return;
    }
    const lastLoaded = engine.frames.length ? Number(engine.frames[engine.frames.length - 1].t || 0) : 0;
    if (lastLoaded >= targetTime + 15 || engine.nextFetch >= engine.totalFrames) {
        return;
    }

    state.playback.fieldLoading = true;
    try {
        let loads = 0;
        while (loads < 3) {
            const currentLast = engine.frames.length ? Number(engine.frames[engine.frames.length - 1].t || 0) : 0;
            if (currentLast >= targetTime + 15 || engine.nextFetch >= engine.totalFrames) {
                break;
            }
            await engine.loadMore();
            loads += 1;
        }
    } finally {
        state.playback.fieldLoading = false;
    }
}

function interpolateFieldFrame(targetTime) {
    if (state.playback.telemetryScene?.field_drivers?.length) {
        const drivers = state.playback.telemetryScene.field_drivers.map((driver) => {
            const times = driver.t || [];
            if (!times.length) {
                return null;
            }
            const idx = findSegmentIndex(times, targetTime);
            const nextIdx = Math.min(idx + 1, times.length - 1);
            const t0 = Number(times[idx] || 0);
            const t1 = Number(times[nextIdx] || t0);
            const alpha = t1 > t0 ? clamp((targetTime - t0) / (t1 - t0), 0, 1) : 0;
            return {
                driver: driver.driver,
                x: lerp(Number(driver.x[idx] || 0), Number(driver.x[nextIdx] || driver.x[idx] || 0), alpha),
                y: lerp(Number(driver.y[idx] || 0), Number(driver.y[nextIdx] || driver.y[idx] || 0), alpha),
                lap: alpha < 0.5 ? Number(driver.lap[idx] || 1) : Number(driver.lap[nextIdx] || driver.lap[idx] || 1),
                compound: null,
                speed_kph: lerp(Number(driver.speed[idx] || 0), Number(driver.speed[nextIdx] || driver.speed[idx] || 0), alpha),
                total_distance: lerp(Number(driver.progress[idx] || 0), Number(driver.progress[nextIdx] || driver.progress[idx] || 0), alpha),
                s: 0,
            };
        }).filter(Boolean);

        return {
            t: targetTime,
            race_state: 'GREEN',
            drivers,
        };
    }

    const engine = state.playback.fieldEngine;
    if (!engine || !engine.frames.length) {
        return null;
    }

    const frames = engine.frames;
    const times = frames.map((frame) => Number(frame.t || 0));
    const idx = findSegmentIndex(times, targetTime);
    const nextIdx = Math.min(idx + 1, frames.length - 1);
    const frameA = frames[idx];
    const frameB = frames[nextIdx] || frameA;
    const t0 = Number(frameA?.t || 0);
    const t1 = Number(frameB?.t || t0);
    const alpha = t1 > t0 ? clamp((targetTime - t0) / (t1 - t0), 0, 1) : 0;

    const nextByDriver = new Map((frameB?.drivers || []).map((driver) => [driver.driver, driver]));
    const drivers = (frameA?.drivers || [])
        .filter((driver) => driver.driver !== 'FER_AI')
        .map((driver) => {
            const nextDriver = nextByDriver.get(driver.driver) || driver;
            return {
                ...driver,
                x: lerp(Number(driver.x || 0), Number(nextDriver.x || driver.x || 0), alpha),
                y: lerp(Number(driver.y || 0), Number(nextDriver.y || driver.y || 0), alpha),
                s: lerp(Number(driver.s || 0), Number(nextDriver.s || driver.s || 0), alpha),
                total_distance: lerp(Number(driver.total_distance || 0), Number(nextDriver.total_distance || driver.total_distance || 0), alpha),
                lap: alpha < 0.5 ? driver.lap : nextDriver.lap,
                compound: alpha < 0.5 ? driver.compound : nextDriver.compound,
                driver: driver.driver,
            };
        });

    return {
        t: targetTime,
        race_state: String(frameA?.race_state || 'GREEN'),
        drivers,
    };
}

function buildPlaybackFrame(snapshot, fieldFrame) {
    const [x, y] = sToXY(state.playback.track, snapshot.s);
    const aiDriver = {
        driver: 'FER_AI',
        x,
        y,
        s: snapshot.s,
        lap: snapshot.lap,
        compound: snapshot.compound,
        total_distance: snapshot.total_distance,
        gap_to_leader: 0,
        gap_ahead: null,
        in_pit: false,
        out_of_race: false,
        finished: false,
        speed_kph: snapshot.speed_kph,
    };

    const drivers = state.playback.mode === 'field' && fieldFrame
        ? [...fieldFrame.drivers, aiDriver]
        : [aiDriver];

    drivers.sort((left, right) => Number(right.total_distance || 0) - Number(left.total_distance || 0));
    const leaderDistance = drivers.length ? Number(drivers[0].total_distance || 0) : 0;
    drivers.forEach((driver, index) => {
        driver.position = index + 1;
        driver.gap_to_leader = Math.max(0, leaderDistance - Number(driver.total_distance || 0));
        driver.gap_ahead = index === 0 ? null : Math.max(0, Number(drivers[index - 1].total_distance || 0) - Number(driver.total_distance || 0));
    });

    return {
        t: snapshot.time,
        lap: snapshot.lap,
        race_state: snapshot.state,
        drivers,
    };
}

function renderNeighbors(frame) {
    if (!elements.neighborsList) {
        return;
    }
    if (!frame?.drivers?.length) {
        elements.neighborsList.innerHTML = '<div class="muted">No nearby cars.</div>';
        return;
    }

    const aiIndex = frame.drivers.findIndex((driver) => driver.driver === 'FER_AI');
    const aiDriver = aiIndex >= 0 ? frame.drivers[aiIndex] : null;
    const start = Math.max(0, aiIndex - 2);
    const end = Math.min(frame.drivers.length, aiIndex + 3);
    const visible = frame.drivers.slice(start, end);

    elements.neighborsList.innerHTML = visible.map((driver) => `
        <div class="neighbor-row ${driver.driver === 'FER_AI' ? 'is-ai' : ''}">
            <div class="neighbor-pos">${escapeHtml(formatPosition(driver.position))}</div>
            <div class="neighbor-name">${escapeHtml(driver.driver)}</div>
            <div class="neighbor-gap">${driver.driver === 'FER_AI' ? 'SELF' : escapeHtml(formatRelativeGapMeters(Number(driver.total_distance || 0) - Number(aiDriver?.total_distance || 0)))}</div>
        </div>
    `).join('');
}

function updatePlaybackMetrics(snapshot, frame) {
    const aiDriver = frame?.drivers?.find((driver) => driver.driver === 'FER_AI');
    elements.metricSpeed.textContent = formatSpeed(snapshot.speed_kph);
    elements.metricRaceKm.textContent = formatKm(snapshot.progress / 1000);
    elements.metricTrackKm.textContent = formatKm(snapshot.s / 1000);
    elements.metricLap.textContent = String(snapshot.lap || '-');
    elements.metricCompound.textContent = snapshot.compound || '-';
    elements.metricState.textContent = snapshot.state || '-';
    elements.metricPosition.textContent = aiDriver ? formatPosition(aiDriver.position) : 'SOLO';
    elements.metricGapAhead.textContent = aiDriver ? formatGapMeters(aiDriver.gap_ahead) : '-';
    renderNeighbors(frame);
}

function renderPlayback() {
    const replay = state.playback.replay;
    const track = state.playback.track;
    if (!replay || !track || !state.playback.carRenderer) {
        renderPlaybackEmpty('Select an episode to visualize movement on track.');
        return;
    }

    const snapshot = interpolateReplaySnapshot(replay, state.playback.currentTime);
    if (!snapshot) {
        renderPlaybackEmpty('Replay data is unavailable.');
        return;
    }

    if (state.playback.mode === 'field') {
        ensureFieldCoverage(state.playback.currentTime + 10).catch((error) => console.warn(error));
    }

    const fieldFrame = state.playback.mode === 'field' ? interpolateFieldFrame(state.playback.currentTime) : null;
    const playbackFrame = buildPlaybackFrame(snapshot, fieldFrame);
    const scene = getPlaybackCanvasScene();
    const aiWorldDriver = playbackFrame.drivers.find((driver) => driver.driver === 'FER_AI') || playbackFrame.drivers[0] || null;
    const transform = scene ? buildPlaybackTransform(track, scene.width, scene.height, {
        viewMode: state.playback.view,
        focusPoint: aiWorldDriver ? [aiWorldDriver.x, aiWorldDriver.y] : null,
    }) : null;
    if (!scene || !transform) {
        renderPlaybackEmpty('Track geometry is unavailable for this replay.');
        return;
    }

    drawPlaybackBackdrop(scene.ctx, scene.width, scene.height, snapshot.state);
    drawPlaybackTrack(scene.ctx, track, transform);
    const renderFrame = {
        ...playbackFrame,
        drivers: playbackFrame.drivers.map((driver) => {
            const [screenX, screenY] = worldToPlaybackScreen([driver.x, driver.y], transform);
            return {
                ...driver,
                x: screenX,
                y: screenY,
                screen: true,
                compact_label: driver.driver !== 'FER_AI' && playbackFrame.drivers.length > 8,
            };
        }),
    };
    state.playback.carRenderer.render(scene.ctx, renderFrame, transform, {
        showTrails: false,
        followDriver: 'FER_AI',
    });
    updatePlaybackTimeline();
    updatePlaybackMetrics(snapshot, renderFrame);
}

function setPlaybackTime(timeSeconds) {
    state.playback.currentTime = clamp(Number(timeSeconds || 0), 0, state.playback.duration || 0);
    renderPlayback();
}

function playbackTick(timestamp) {
    if (!state.playback.playing) {
        state.playback.rafId = null;
        return;
    }

    if (!state.playback.lastTickMs) {
        state.playback.lastTickMs = timestamp;
    }
    const deltaSeconds = ((timestamp - state.playback.lastTickMs) / 1000) * state.playback.speed;
    state.playback.lastTickMs = timestamp;
    const nextTime = state.playback.currentTime + deltaSeconds;

    if (nextTime >= state.playback.duration) {
        setPlaybackTime(state.playback.duration);
        stopPlayback();
        return;
    }

    setPlaybackTime(nextTime);
    state.playback.rafId = requestAnimationFrame(playbackTick);
}

function startPlayback() {
    if (!state.playback.replay) {
        return;
    }
    state.playback.playing = true;
    state.playback.lastTickMs = 0;
    updatePlaybackControls();
    state.playback.rafId = requestAnimationFrame(playbackTick);
}

function togglePlayback() {
    if (state.playback.playing) {
        stopPlayback();
    } else {
        startPlayback();
    }
}

async function loadRuns() {
    const payload = await fetchJson('/api/fer_ai/runs');
    state.runs = payload.runs || [];

    elements.runSelect.innerHTML = '';
    if (!state.runs.length) {
        renderEmptyState('No FER_AI runs found under season_sim/rl/out/fer_ai');
        return;
    }

    state.runs.forEach((run) => {
        const option = document.createElement('option');
        option.value = run.id;
        option.textContent = `${run.event || run.id} | seed ${run.seed ?? '-'}`;
        if (!state.runId || state.runId === run.id) {
            option.selected = true;
        }
        elements.runSelect.appendChild(option);
    });

    const initialRunId = elements.runSelect.value;
    await loadRun(initialRunId);
}

async function loadRun(runId) {
    state.runId = runId;
    state.run = await fetchJson(`/api/fer_ai/run?run=${encodeURIComponent(runId)}`);
    const bestRound = state.run.summary?.best_round;
    const lastRound = state.run.rounds?.length ? state.run.rounds[state.run.rounds.length - 1].round : null;
    const targetRound = lastRound ?? bestRound;

    renderRunSummary();
    state.roundIndex = targetRound;
    renderRunCharts();
    renderRoundTable();

    if (targetRound !== null && targetRound !== undefined) {
        await loadRound(targetRound, { preserveSelection: true });
    } else {
        renderEmptyState('Selected run has no round logs.');
    }
}

async function loadRound(roundIndex, options = {}) {
    state.roundIndex = roundIndex;
    state.round = await fetchJson(`/api/fer_ai/round?run=${encodeURIComponent(state.runId)}&round=${roundIndex}`);
    renderRunCharts();
    renderRoundTable();
    renderRoundDetail();
    renderEpisodeOptions();

    const availableEpisodes = state.round.available_episodes || [];
    const nextEpisode = options.preserveSelection && availableEpisodes.includes(state.episodeIndex)
        ? state.episodeIndex
        : availableEpisodes[0];

    if (nextEpisode === undefined) {
        state.episode = null;
        renderEpisode();
        renderPlaybackEmpty('No evaluation episode available for this round.');
        return;
    }
    await loadEpisode(nextEpisode);
}

async function loadEpisode(episodeIndex) {
    state.episodeIndex = episodeIndex;
    state.episode = await fetchJson(
        `/api/fer_ai/episode?run=${encodeURIComponent(state.runId)}&round=${state.roundIndex}&episode=${episodeIndex}`
    );
    renderEpisodeOptions();
    renderEpisode();
    await loadPlaybackAssets();
}

function bindEvents() {
    elements.runSelect.addEventListener('change', () => {
        loadRun(elements.runSelect.value).catch((error) => showToast(error.message, 'toast-sc'));
    });
    elements.refreshBtn.addEventListener('click', () => {
        loadRuns()
            .then(() => showToast('FER_AI runs refreshed'))
            .catch((error) => showToast(error.message, 'toast-sc'));
    });
    elements.episodeSelect.addEventListener('change', () => {
        const episode = Number(elements.episodeSelect.value);
        if (!Number.isNaN(episode)) {
            loadEpisode(episode).catch((error) => showToast(error.message, 'toast-sc'));
        }
    });
    elements.playbackToggle?.addEventListener('click', () => {
        togglePlayback();
    });
    elements.playbackScrubber?.addEventListener('input', () => {
        stopPlayback();
        setPlaybackTime(Number(elements.playbackScrubber.value));
    });
    elements.playbackMode?.querySelectorAll('[data-mode]').forEach((button) => {
        button.addEventListener('click', () => {
            setPlaybackMode(button.dataset.mode || 'solo');
        });
    });
    elements.playbackView?.querySelectorAll('[data-view]').forEach((button) => {
        button.addEventListener('click', () => {
            setPlaybackView(button.dataset.view || 'full');
        });
    });
    elements.playbackSpeed?.querySelectorAll('[data-speed]').forEach((button) => {
        button.addEventListener('click', () => {
            setPlaybackSpeed(Number(button.dataset.speed || 1));
        });
    });
}

async function init() {
    initializePlayback();
    updatePlaybackControls();
    renderPlaybackEmpty('Select an episode to visualize movement on track.');
    bindEvents();
    try {
        await loadRuns();
    } catch (error) {
        console.error(error);
        renderEmptyState(error.message);
        showToast(error.message, 'toast-sc');
    }
}

init();
