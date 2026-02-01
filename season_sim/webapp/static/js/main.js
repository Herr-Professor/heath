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

            // Update UI
            if (this.elements.trackName) {
                this.elements.trackName.textContent = meta.event || event;
            }
            if (this.elements.lapTotal) {
                this.elements.lapTotal.textContent = meta.total_laps || '?';
            }

            // Render first frame
            this._renderFrame(this.engine.currentFrame());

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

            let frame = null;
            for (let i = 0; i < framesToAdvance; i++) {
                frame = await this.engine.step();
            }

            if (frame) {
                this._renderFrame(frame);
            }
        }

        this.raf = requestAnimationFrame(() => this._tick());
    }

    _renderFrame(frame) {
        if (!frame) return;

        const prevFrame = this.lastFrame;

        // Render track
        const raceState = frame.race_state || 'GREEN';
        const transform = this.trackRenderer.render(raceState);

        // Render cars
        if (transform) {
            this.carRenderer.render(
                this.trackRenderer.ctx,
                frame,
                transform,
                {
                    showTrails: this.showTrails,
                    followDriver: this.followDriver
                }
            );
        }

        // Update timing tower
        this.timingTower.update(frame, prevFrame);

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
        if (this.followDriver && transform) {
            const followed = frame.drivers.find(d => d.driver === this.followDriver);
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
        this._renderFrame(this.engine.currentFrame());
    }

    async _skip(seconds) {
        if (!this.engine) return;

        const frame = await this.engine.seekByTime(seconds);
        if (frame) {
            this._renderFrame(frame);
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
