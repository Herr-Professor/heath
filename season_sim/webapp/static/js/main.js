/**
 * Main Application - F1 Race Replay Orchestrator
 * Ties together all components and manages application state
 */

import { fetchEvents, fetchRaceMeta, fetchTrack } from './api.js';
import { RaceEngine } from './race_engine.js';
import { TrackRenderer } from './track_renderer.js';
import { CarRenderer } from './car_renderer.js';
import { TimingTower } from './timing_tower.js';
import { TelemetryPanel } from './telemetry.js';
import { Controls } from './controls.js';
import { Overlays } from './overlays.js';
import { findLeaderDriverId, rankDriversByProgress } from './race_order.js';

class RaceReplayApp {
    constructor() {
        this.engine = null;
        this.trackRenderer = null;
        this.carRenderer = null;
        this.timingTower = null;
        this.telemetry = null;
        this.controls = null;
        this.overlays = null;

        this.raf = null;
        this.lastFrameTime = 0;
        this.playbackSpeed = 1;
        this.lastFrame = null;
        this.followDriver = null;
        this.showTrails = false;
        this.timeAccumulator = 0;
        this.gridFrame = null;
        this.gridBlendSeconds = 2.0;

        this.elements = {};
        this._bindElements();
        this._initComponents();
        this._bindEvents();
        this._init();
    }

    _bindElements() {
        this.elements = {
            eventSelect: document.getElementById('event-select'),
            loadBtn: document.getElementById('load-btn'),
            trackCanvas: document.getElementById('track-canvas'),
            leaderboard: document.getElementById('leaderboard'),
            lapCurrent: document.getElementById('lap-current'),
            lapTotal: document.getElementById('lap-total'),
            raceTimer: document.getElementById('race-timer'),
            raceState: document.getElementById('race-state'),
            scBanner: document.getElementById('sc-banner'),
            toast: document.getElementById('toast'),
            trackName: document.getElementById('track-name'),
            telemetryPanel: document.getElementById('telemetry-panel'),
            weatherTrack: document.getElementById('weather-track'),
            weatherWind: document.getElementById('weather-wind'),
            weatherCondition: document.getElementById('weather-condition'),
            fullscreenBtn: document.getElementById('fullscreen-btn'),
            app: document.getElementById('app'),
            overlayContainer: document.getElementById('overlay-container')
        };
    }

    _initComponents() {
        // Track & Car renderers
        this.trackRenderer = new TrackRenderer(this.elements.trackCanvas);
        this.carRenderer = new CarRenderer();

        // Timing tower
        this.timingTower = new TimingTower(this.elements.leaderboard);
        this.timingTower.onDriverClick((driverId) => {
            this._focusOnDriver(driverId);
        });

        // Telemetry panel
        this.telemetry = new TelemetryPanel(this.elements.telemetryPanel);

        // Controls
        this.controls = new Controls({
            onPlay: () => this._play(),
            onPause: () => this._pause(),
            onSeek: (idx) => this._seek(idx),
            onSpeedChange: (speed) => this._setSpeed(speed),
            onSkip: (seconds) => this._skip(seconds),
            onViewModeChange: (mode, data) => this._handleViewMode(mode, data),
            onFullscreen: () => this._toggleFullscreen(),
            onTrailsToggle: (enabled) => this._toggleTrails(enabled)
        });

        // Overlays
        this.overlays = new Overlays(this.elements.overlayContainer);
    }

    _bindEvents() {
        // Event selector
        if (this.elements.eventSelect) {
            this.elements.eventSelect.addEventListener('change', () => this._loadRace());
        }

        // Load button
        if (this.elements.loadBtn) {
            this.elements.loadBtn.addEventListener('click', () => this._loadRace());
        }

        // Fullscreen button
        if (this.elements.fullscreenBtn) {
            this.elements.fullscreenBtn.addEventListener('click', () => this._toggleFullscreen());
        }

        // Timing tower sort controls
        document.querySelectorAll('.tower-controls [data-sort]').forEach(btn => {
            btn.addEventListener('click', () => {
                const mode = btn.dataset.sort || 'position';
                this.timingTower.setSortMode(mode);
            });
        });

        // Canvas interactions (zoom/pan)
        this._setupCanvasInteractions();
    }

    _setupCanvasInteractions() {
        const canvas = this.elements.trackCanvas;
        if (!canvas) return;

        let isDragging = false;
        let lastX = 0, lastY = 0;

        // Zoom with mouse wheel
        canvas.addEventListener('wheel', (e) => {
            e.preventDefault();
            const delta = e.deltaY > 0 ? 0.9 : 1.1;
            const currentCamera = this.trackRenderer.camera || { x: 0, y: 0, zoom: 1 };
            const newZoom = Math.max(0.5, Math.min(5, currentCamera.zoom * delta));
            this.trackRenderer.setCamera({ zoom: newZoom });
        }, { passive: false });

        // Pan with drag
        canvas.addEventListener('mousedown', (e) => {
            isDragging = true;
            lastX = e.clientX;
            lastY = e.clientY;
            canvas.style.cursor = 'grabbing';
        });

        window.addEventListener('mousemove', (e) => {
            if (!isDragging) return;
            const dx = e.clientX - lastX;
            const dy = e.clientY - lastY;
            lastX = e.clientX;
            lastY = e.clientY;

            const currentCamera = this.trackRenderer.camera || { x: 0, y: 0, zoom: 1 };
            this.trackRenderer.setCamera({
                x: currentCamera.x + dx,
                y: currentCamera.y + dy
            });
        });

        window.addEventListener('mouseup', () => {
            isDragging = false;
            canvas.style.cursor = 'grab';
        });

        canvas.style.cursor = 'grab';
    }

    async _init() {
        try {
            // Load available events
            const data = await fetchEvents();
            const events = data?.events || [];

            if (this.elements.eventSelect) {
                events.forEach(ev => {
                    const opt = document.createElement('option');
                    opt.value = ev;
                    opt.textContent = ev.replace(/_/g, ' ');
                    this.elements.eventSelect.appendChild(opt);
                });
            }

            // Auto-load first event
            if (events.length > 0) {
                const preferred = 'Saudi_Arabian_Grand_Prix';
                if (events.includes(preferred) && this.elements.eventSelect) {
                    this.elements.eventSelect.value = preferred;
                }
                await this._loadRace();
            } else {
                this._showToast('No events found', 'error');
            }
        } catch (err) {
            console.error('Init failed:', err);
            this._showToast('Failed to load events', 'error');
        }
    }

    async _loadRace() {
        const event = this.elements.eventSelect?.value;
        if (!event) return;

        // Stop current playback
        this._pause();
        this.followDriver = null;
        this.timingTower.selectDriver(null, { scroll: false });

        try {
            // Show loading state
            this._showToast('Loading race data...');

            // Fetch race metadata
            const meta = await fetchRaceMeta(event);
            const track = await fetchTrack(event);

            // Setup engine
            this.engine = new RaceEngine(event, meta.fps || 30);
            this.engine.setMeta(meta);
            await this.engine.prime();

            // Setup track renderer
            this.trackRenderer.setTrack(track);
            this.trackRenderer.resetCamera();

            // Build pre-start grid frame
            const gridInfo = this._buildGridFrame(this.engine.currentFrame());
            this.gridFrame = gridInfo ? gridInfo.frame : null;
            this.gridSlots = gridInfo ? gridInfo.slots : null;

            // Setup driver colors
            const colorMap = {};
            const teamMap = {};
            (meta.drivers || []).forEach(d => {
                colorMap[d.abbr] = d.color;
                teamMap[d.abbr] = d.team;
            });

            this.carRenderer.setDriverColors(colorMap);
            this.carRenderer.setDriverTeams(teamMap);
            this.timingTower.setDriverColors(colorMap);
            this.telemetry.setDriverColors(colorMap);
            if (this.telemetry && meta.track_length_m) {
                this.telemetry.trackLength = meta.track_length_m;
            }
            this.telemetry.setTrackDirection(meta.track_direction);

            // Update UI
            if (this.elements.trackName) {
                this.elements.trackName.textContent = meta.event || event;
            }
            if (this.elements.lapTotal) {
                this.elements.lapTotal.textContent = meta.total_laps || '?';
            }

            // Render first frame (pre-start grid)
            const current = this.engine.currentFrame();
            const next = this.engine.frames[this.engine.cursor + 1] || null;
            const renderFrame = this._getRenderFrame(current, next, 0);
            this._renderFrame(current, renderFrame);

            // Generate Timeline Markers
            this._generateTimelineMarkers();

            // Show Session Start Message
            if (this.overlays) {
                this.overlays.showRaceDirectorMessage('SESSION STARTED', `Tracking ${meta.total_laps} Laps at ${meta.event}`, 'info');
            }

            this._showToast(`Loaded: ${event.replace(/_/g, ' ')}`);

        } catch (err) {
            console.error('Load failed:', err);
            this._showToast('Failed to load race', 'error');
        }
    }

    _generateTimelineMarkers() {
        if (!this.engine || !this.engine.frames) return;

        const markers = [];
        const frames = this.engine.frames;
        let activeState = null;
        let stateStartIdx = 0;

        // 1. Analyze for Race State (SC/VSC)
        for (let i = 0; i < frames.length; i++) {
            const frame = frames[i];
            const state = frame.race_state;

            if (state !== activeState) {
                // State changed
                if (activeState === 'SC' || activeState === 'VSC') {
                    // End of SC/VSC period
                    markers.push({
                        type: activeState,
                        index: stateStartIdx,
                        time: frames[stateStartIdx].t,
                        label: activeState,
                        durationIndex: i - stateStartIdx,
                        duration: frame.t - frames[stateStartIdx].t
                    });
                }

                if (state === 'SC' || state === 'VSC') {
                    // Start of SC/VSC period
                    activeState = state;
                    stateStartIdx = i;
                } else {
                    activeState = null;
                }
            }
        }

        // Close open state at end
        if (activeState === 'SC' || activeState === 'VSC') {
            markers.push({
                type: activeState,
                index: stateStartIdx,
                time: frames[stateStartIdx].t,
                label: activeState,
                durationIndex: frames.length - stateStartIdx,
                duration: frames[frames.length - 1].t - frames[stateStartIdx].t
            });
        }

        // 2. Add Start/Finish
        markers.push({ type: 'flag-green', index: 0, time: 0, label: 'START' });
        markers.push({ type: 'flag-checkered', index: frames.length - 1, time: frames[frames.length - 1].t, label: 'FINISH' });

        this.controls.setTimelineMarkers(markers);
    }

    _play() {
        if (!this.engine) return;
        this.engine.playing = true;
        this.lastFrameTime = performance.now();
        this._tick();
    }

    _pause() {
        if (this.engine) {
            this.engine.playing = false;
        }
        if (this.raf) {
            cancelAnimationFrame(this.raf);
            this.raf = null;
        }
    }

    async _tick() {
        if (!this.engine || !this.engine.playing) return;

        const now = performance.now();
        const dt = (now - this.lastFrameTime) / 1000; // seconds
        this.lastFrameTime = now;

        // Cumulative time to advance
        this.timeAccumulator += dt * this.playbackSpeed;

        const stepTime = 1 / (this.engine.fps || 30);
        let framesToAdvance = 0;

        while (this.timeAccumulator >= stepTime) {
            this.timeAccumulator -= stepTime;
            framesToAdvance++;
        }

        if (framesToAdvance > 0) {
            // Cap to avoid spiral of death if tab was backgrounded
            if (framesToAdvance > 60) {
                framesToAdvance = 1;
                this.timeAccumulator = 0;
            }

            for (let i = 0; i < framesToAdvance; i++) {
                await this.engine.step();
            }
        }

        const current = this.engine.currentFrame();
        const next = this.engine.frames[this.engine.cursor + 1] || null;
        const subFrame = Math.min(1, Math.max(0, this.timeAccumulator / stepTime));
        const renderFrame = this._getRenderFrame(current, next, subFrame);
        if (current && renderFrame) {
            this._renderFrame(current, renderFrame);
        }

        this.raf = requestAnimationFrame(() => this._tick());
    }

    _renderFrame(frame, renderFrame = frame) {
        if (!frame || !renderFrame) return;

        const prevFrame = this.lastFrame;
        const focusDriverId = this._resolveFocusDriver(frame);

        // Render track
        const raceState = frame.race_state || 'GREEN';
        if (this._isGridActive(frame) && this.gridSlots) {
            this.trackRenderer.setGridOverlay(this.gridSlots);
        } else {
            this.trackRenderer.clearGridOverlay();
        }
        const transform = this.trackRenderer.render(raceState);

        // Render cars
        if (transform) {
            const spacedFrame = this._applyPackSpacing(renderFrame);
            const visibleDrivers = (spacedFrame.drivers || []).filter(d => !d.in_pit && !d.out_of_race);
            const visibleFrame = { ...spacedFrame, drivers: visibleDrivers };
            this.carRenderer.render(
                this.trackRenderer.ctx,
                visibleFrame,
                transform,
                {
                    showTrails: this.showTrails,
                    followDriver: focusDriverId
                }
            );
        }

        // Update timing tower
        this.timingTower.update(frame, prevFrame);
        if (!this.followDriver && focusDriverId) {
            this.timingTower.selectDriver(focusDriverId, { scroll: false });
        }

        // Update telemetry
        this.telemetry.update(frame, prevFrame);

        // Update HUD
        this._updateHUD(frame);

        // Update timeline
        this.controls.updateTimeline(
            this.engine.cursor,
            this.engine.frames.length - 1,
            frame.t,
            this.engine.getTotalTime()
        );

        // Handle safety car banner
        this._handleSafetyCarBanner(frame.race_state);

        // Detect and announce overtakes
        if (prevFrame) {
            this._detectOvertakes(frame, prevFrame);
        }

        // Follow driver camera
        if (focusDriverId && transform) {
            const followed = renderFrame.drivers.find(d => d.driver === focusDriverId);
            if (followed) {
                const [sx, sy] = this.carRenderer.getDriverScreenPosition(followed, transform);
                const centerX = this.elements.trackCanvas.width / (2 * (window.devicePixelRatio || 1));
                const centerY = this.elements.trackCanvas.height / (2 * (window.devicePixelRatio || 1));

                // Smooth camera follow
                const dx = centerX - sx;
                const dy = centerY - sy;
                const currentCamera = this.trackRenderer.camera;
                this.trackRenderer.setCamera({
                    x: currentCamera.x + dx * 0.1,
                    y: currentCamera.y + dy * 0.1
                });
            }
        }

        this.lastFrame = frame;
    }

    _resolveFocusDriver(frame) {
        if (this.followDriver) return this.followDriver;
        const ranked = rankDriversByProgress(frame);
        const activeLeader = ranked.find(d => !d.in_pit && !d.out_of_race);
        if (activeLeader) return activeLeader.driver;
        return findLeaderDriverId(frame);
    }

    _isGridActive(frame) {
        if (!this.engine || !frame) return false;
        if (!this.engine.playing && this.engine.cursor === 0) return true;
        return (frame.t || 0) <= this.gridBlendSeconds;
    }

    _getRenderFrame(current, next, subFrame) {
        if (!current) return null;

        const gridInfo = this._buildGridFrame(current);
        if (gridInfo) {
            this.gridFrame = gridInfo.frame;
            this.gridSlots = gridInfo.slots;
        }

        // Pre-start grid arrangement when paused at start
        if (this.engine && !this.engine.playing && this.engine.cursor === 0 && this.gridFrame) {
            return this.gridFrame;
        }

        let render = current;
        if (next && subFrame > 0) {
            render = this._interpolateFrames(current, next, subFrame);
        }

        const t = current.t || 0;
        if (this.gridFrame && t <= this.gridBlendSeconds) {
            const blend = this.gridBlendSeconds > 0 ? Math.min(1, t / this.gridBlendSeconds) : 1;
            render = this._interpolateFrames(this.gridFrame, render, blend);
            if (render && render.drivers) {
                render = {
                    ...render,
                    drivers: render.drivers.map(d => ({ ...d, grid_mode: true }))
                };
            }
        }

        return render;
    }

    _interpolateFrames(frameA, frameB, t) {
        if (!frameA || !frameB) return frameA;
        const track = this.trackRenderer?.track;
        const sArr = track?.s || [];
        const pts = track?.ref_points || [];
        const trackLen = frameA.track_length || frameA.track_length_m || track?.total_length || (sArr.length ? sArr[sArr.length - 1] : 0);
        const useTrack = sArr.length > 1 && pts.length === sArr.length;

        const nextByDriver = new Map();
        frameB.drivers.forEach(d => nextByDriver.set(d.driver, d));

        const drivers = frameA.drivers.map(d => {
            const nd = nextByDriver.get(d.driver);
            if (!nd) return d;

            const s1 = Number.isFinite(d.s) ? d.s : null;
            const s2 = Number.isFinite(nd.s) ? nd.s : null;

            let x = d.x;
            let y = d.y;
            let s = d.s;

            const gridMode = d.grid_mode || nd.grid_mode;
            if (gridMode) {
                x = d.x + (nd.x - d.x) * t;
                y = d.y + (nd.y - d.y) * t;
                if (Number.isFinite(d.s) && Number.isFinite(nd.s)) {
                    s = d.s + (nd.s - d.s) * t;
                }
            } else if (trackLen > 0 && s1 != null && s2 != null) {
                let a = s1;
                let b = s2;
                const delta = b - a;
                if (Math.abs(delta) > trackLen * 0.5) {
                    if (delta > 0) {
                        a += trackLen;
                    } else {
                        b += trackLen;
                    }
                }
                const sInterp = a + (b - a) * t;
                const sWrapped = this._wrapS(sInterp, trackLen);
                if (useTrack) {
                    const [tx, ty] = this._sToXY(track, sWrapped);
                    x = tx;
                    y = ty;
                } else {
                    x = d.x + (nd.x - d.x) * t;
                    y = d.y + (nd.y - d.y) * t;
                }
                s = sWrapped;
            } else {
                x = d.x + (nd.x - d.x) * t;
                y = d.y + (nd.y - d.y) * t;
                if (Number.isFinite(d.s) && Number.isFinite(nd.s)) {
                    s = d.s + (nd.s - d.s) * t;
                }
            }

            return { ...d, x, y, s };
        });

        return { ...frameA, drivers };
    }

    _applyPackSpacing(frame) {
        if (!frame || !frame.drivers || !this.trackRenderer?.track || !this.trackRenderer.transform) return frame;
        if (frame.drivers.some(d => d.grid_mode)) return frame;

        const track = this.trackRenderer.track;
        const sArr = track?.s || [];
        const trackLen = frame.track_length || frame.track_length_m || track?.total_length || (sArr.length ? sArr[sArr.length - 1] : 0);
        if (!trackLen) return frame;

        const scale = this.trackRenderer.transform.scale || 1;
        const lanePx = 8;
        const laneWorld = lanePx / scale;
        const packGap = 18; // meters along track

        const drivers = frame.drivers.map(d => ({ ...d }));
        const sorted = [...drivers].sort((a, b) => (b.total_distance || 0) - (a.total_distance || 0));

        const applyPack = (pack) => {
            if (!pack.length) return;
            const offsets = [0, -1, 1, -2, 2, -3, 3];
            pack.forEach((d, idx) => {
                const mult = offsets[idx] ?? 0;
                const offset = mult * laneWorld;
                if (offset !== 0) {
                    const sVal = Number.isFinite(d.s) ? d.s : (d.total_distance % trackLen);
                    const [nx, ny] = this._trackNormal(track, sVal, trackLen);
                    d.x += nx * offset;
                    d.y += ny * offset;
                }
                if (pack.length >= 3) {
                    d.compact_label = true;
                }
            });
        };

        let pack = [];
        let prevDist = null;
        sorted.forEach(d => {
            const dist = d.total_distance || 0;
            if (prevDist === null || (prevDist - dist) <= packGap) {
                pack.push(d);
            } else {
                applyPack(pack);
                pack = [d];
            }
            prevDist = dist;
        });
        applyPack(pack);

        return { ...frame, drivers };
    }

    _wrapS(sVal, trackLen) {
        if (!trackLen) return sVal;
        const m = sVal % trackLen;
        return m < 0 ? m + trackLen : m;
    }

    _sToXY(track, sVal) {
        const sArr = track?.s || [];
        const pts = track?.ref_points || [];
        if (!sArr.length || sArr.length !== pts.length) return [0, 0];
        if (sVal <= sArr[0]) return pts[0];
        if (sVal >= sArr[sArr.length - 1]) return pts[pts.length - 1];

        let lo = 0;
        let hi = sArr.length - 1;
        while (lo < hi) {
            const mid = Math.floor((lo + hi) / 2);
            if (sArr[mid] < sVal) lo = mid + 1;
            else hi = mid;
        }
        const idx = Math.max(1, lo);
        const s0 = sArr[idx - 1];
        const s1 = sArr[idx];
        const p0 = pts[idx - 1];
        const p1 = pts[idx];
        const denom = s1 - s0;
        const t = denom > 0 ? (sVal - s0) / denom : 0;
        return [
            p0[0] + (p1[0] - p0[0]) * t,
            p0[1] + (p1[1] - p0[1]) * t
        ];
    }

    _trackNormal(track, sVal, trackLen) {
        const delta = 2;
        const s0 = this._wrapS(sVal - delta, trackLen);
        const s1 = this._wrapS(sVal + delta, trackLen);
        const [x0, y0] = this._sToXY(track, s0);
        const [x1, y1] = this._sToXY(track, s1);
        const tx = x1 - x0;
        const ty = y1 - y0;
        const len = Math.hypot(tx, ty) || 1;
        return [-ty / len, tx / len];
    }

    _trackTangent(track, sVal, trackLen) {
        const [nx, ny] = this._trackNormal(track, sVal, trackLen);
        return [ny, -nx];
    }

    _buildGridFrame(baseFrame) {
        const track = this.trackRenderer?.track;
        if (!baseFrame || !track) return null;
        const sArr = track.s || [];
        const pts = track.ref_points || [];
        const trackLen = baseFrame.track_length || baseFrame.track_length_m || track.total_length || (sArr.length ? sArr[sArr.length - 1] : 0);
        if (!sArr.length || !pts.length || !trackLen) return null;

        const scale = this.trackRenderer?.transform?.scale || 1;
        const startS = Number.isFinite(track.start_s) ? track.start_s : 0;
        const rowSpacingPx = 22;
        const lateralPx = 16;
        const rowSpacing = rowSpacingPx / scale;
        const lateral = lateralPx / scale;
        const gridSpacingMeters = 8;
        const drivers = [...baseFrame.drivers];
        const ordered = [...drivers].sort((a, b) => {
            if (a.position != null && b.position != null) return a.position - b.position;
            const ad = a.total_distance || 0;
            const bd = b.total_distance || 0;
            return bd - ad;
        });

        const posMap = new Map();
        const slots = [];
        const [baseX, baseY] = this._sToXY(track, startS);
        const [tnx, tny] = this._trackNormal(track, startS, trackLen);
        const [ttx, tty] = this._trackTangent(track, startS, trackLen);
        const angle = Math.atan2(-tty, ttx);
        ordered.forEach((d, i) => {
            const row = Math.floor(i / 2);
            const side = i % 2 === 0 ? -1 : 1;
            const sPos = this._wrapS(startS - row * gridSpacingMeters, trackLen);
            const cx = baseX - ttx * row * rowSpacing;
            const cy = baseY - tty * row * rowSpacing;
            posMap.set(d.driver, {
                x: cx + tnx * side * lateral,
                y: cy + tny * side * lateral,
                s: sPos,
                grid_side: side,
                grid_mode: true
            });
            slots.push({
                x: cx + tnx * side * lateral,
                y: cy + tny * side * lateral,
                angle: angle,
                widthPx: 22,
                heightPx: 10
            });
        });

        const driversGrid = drivers.map(d => {
            const p = posMap.get(d.driver);
            if (!p) return d;
            return { ...d, x: p.x, y: p.y, s: p.s, grid_side: p.grid_side, grid_mode: true };
        });

        return { frame: { ...baseFrame, drivers: driversGrid }, slots };
    }

    _updateHUD(frame) {
        if (this.elements.lapCurrent) {
            this.elements.lapCurrent.textContent = frame.lap || 0;
        }

        if (this.elements.raceTimer) {
            this.elements.raceTimer.textContent = this._formatTime(frame.t);
        }

        if (this.elements.raceState) {
            const state = frame.race_state || 'GREEN';
            this.elements.raceState.textContent = state;
            this.elements.raceState.className = `race-state-badge ${state.toLowerCase()}`;
        }
    }

    _handleSafetyCarBanner(state) {
        const banner = this.elements.scBanner;
        if (!banner) return;

        if (state === 'SC') {
            banner.textContent = 'SAFETY CAR';
            banner.className = 'sc-banner sc show';
        } else if (state === 'VSC') {
            banner.textContent = 'VIRTUAL SAFETY CAR';
            banner.className = 'sc-banner vsc show';
        } else {
            banner.className = 'sc-banner';
        }
    }

    _detectOvertakes(frame, prevFrame) {
        const currPositions = {};
        const prevPositions = {};

        frame.drivers.forEach(d => currPositions[d.driver] = d.position);
        prevFrame.drivers.forEach(d => prevPositions[d.driver] = d.position);

        for (const driver in currPositions) {
            const prev = prevPositions[driver];
            const curr = currPositions[driver];

            if (prev !== undefined && curr < prev) {
                this._showToast(`🏁 Overtake! ${driver} → P${curr}`, 'overtake');
                break; // Only show one at a time
            }
        }
    }

    _seek(idx) {
        if (!this.engine) return;
        this.engine.setTimeIndex(idx);
        const current = this.engine.currentFrame();
        const next = this.engine.frames[this.engine.cursor + 1] || null;
        const renderFrame = this._getRenderFrame(current, next, 0);
        this._renderFrame(current, renderFrame);
    }

    async _skip(seconds) {
        if (!this.engine) return;

        const frame = await this.engine.seekByTime(seconds);
        if (frame) {
            const next = this.engine.frames[this.engine.cursor + 1] || null;
            const renderFrame = this._getRenderFrame(frame, next, 0);
            this._renderFrame(frame, renderFrame);
        }
    }

    _setSpeed(speed) {
        this.playbackSpeed = speed;
    }

    _handleViewMode(mode, data) {
        switch (mode) {
            case 'reset':
                this.followDriver = null;
                this.trackRenderer.resetCamera();
                this.timingTower.selectDriver(null);
                break;

            case 'focus':
                // Focus on driver by position
                if (this.engine && data) {
                    const frame = this.engine.currentFrame();
                    if (frame) {
                        const driver = frame.drivers.find(d => d.position === data);
                        if (driver) {
                            this._focusOnDriver(driver.driver);
                        }
                    }
                }
                break;

            case 'live':
            case 'battle':
            case 'strategy':
                // View mode switch (future: different rendering modes)
                break;
        }
    }

    _focusOnDriver(driverId) {
        this.followDriver = driverId;
        this.timingTower.selectDriver(driverId);
        this._showToast(`Following: ${driverId}`);
    }

    _toggleFullscreen() {
        if (!document.fullscreenElement) {
            document.documentElement.requestFullscreen();
            this.elements.app?.classList.add('fullscreen');
        } else {
            document.exitFullscreen();
            this.elements.app?.classList.remove('fullscreen');
        }
    }

    _toggleTrails(enabled) {
        this.showTrails = enabled;
        if (!enabled) {
            this.carRenderer.history = [];
        }
    }

    _showToast(message, type = 'info') {
        const toast = this.elements.toast;
        if (!toast) return;

        toast.textContent = message;
        toast.className = `toast toast-${type} show`;

        setTimeout(() => {
            toast.classList.remove('show');
        }, 2000);
    }

    _formatTime(seconds) {
        if (seconds == null || isNaN(seconds)) return '0:00.0';
        const mins = Math.floor(seconds / 60);
        const secs = (seconds % 60).toFixed(1).padStart(4, '0');
        return `${mins}:${secs}`;
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.raceApp = new RaceReplayApp();
});
