/**
 * Controls - Premium F1 Broadcast Playback & Timeline
 * Handles: Playback state, timeline markers (SC/VSC/Pit), keyboard shortcuts
 */

export class Controls {
    constructor(options = {}) {
        this.callbacks = {
            onPlay: options.onPlay || (() => { }),
            onPause: options.onPause || (() => { }),
            onSeek: options.onSeek || (() => { }),
            onSpeedChange: options.onSpeedChange || (() => { }),
            onSkip: options.onSkip || (() => { }),
            onViewModeChange: options.onViewModeChange || (() => { }),
            onFullscreen: options.onFullscreen || (() => { }),
            onTrailsToggle: options.onTrailsToggle || (() => { })
        };

        this.isPlaying = false;
        this.currentSpeed = 1;
        this.currentViewMode = 'live';
        this.timelineMarkers = []; // { type, time, label, duration }

        this._bindElements();
        this._bindEvents();
        this._bindKeyboard();
    }

    setTimelineMarkers(markers) {
        this.timelineMarkers = markers;
        this._renderTimelineMarkers();
    }

    _bindElements() {
        this.playPauseBtn = document.getElementById('play-pause-btn');
        this.skipBackBtn = document.getElementById('skip-back-btn');
        this.skipForwardBtn = document.getElementById('skip-forward-btn');
        this.speedSelector = document.getElementById('speed-selector');

        this.timelineContainer = document.querySelector('.timeline');
        this.timelineScrubber = document.getElementById('timeline-scrubber');
        this.timelineFill = document.getElementById('timeline-fill');
        this.timelineCurrent = document.getElementById('timeline-current');
        this.timelineTotal = document.getElementById('timeline-total');

        this.viewModeButtons = document.querySelectorAll('.view-mode-btn');
        this.fullscreenBtn = document.getElementById('fullscreen-btn');
        this.trailsToggle = document.getElementById('trails-toggle');
        this.resetViewBtn = document.getElementById('reset-view-btn');
    }

    _bindEvents() {
        // Play/Pause
        if (this.playPauseBtn) {
            this.playPauseBtn.addEventListener('click', () => this.togglePlay());
        }

        // Skip buttons
        if (this.skipBackBtn) {
            this.skipBackBtn.addEventListener('click', () => this.callbacks.onSkip(-30));
        }
        if (this.skipForwardBtn) {
            this.skipForwardBtn.addEventListener('click', () => this.callbacks.onSkip(30));
        }

        // Speed pills
        if (this.speedSelector) {
            this.speedSelector.addEventListener('click', (e) => {
                const pill = e.target.closest('.speed-pill');
                if (pill) {
                    const speed = parseFloat(pill.dataset.speed);
                    this.setSpeed(speed);
                }
            });
        }

        // Timeline scrubber
        if (this.timelineScrubber) {
            this.timelineScrubber.addEventListener('input', (e) => {
                const value = parseInt(e.target.value, 10);
                this.callbacks.onSeek(value); // Live seek
                this._updateTimelineFill();
            });

            this.timelineScrubber.addEventListener('change', (e) => {
                this.callbacks.onSeek(parseInt(e.target.value, 10)); // Final seek
            });
        }

        // View mode buttons
        this.viewModeButtons.forEach(btn => {
            btn.addEventListener('click', () => {
                const mode = btn.dataset.view;
                this.setViewMode(mode);
            });
        });

        // Fullscreen
        if (this.fullscreenBtn) {
            this.fullscreenBtn.addEventListener('click', () => {
                this.callbacks.onFullscreen();
            });
        }

        // Trails toggle
        if (this.trailsToggle) {
            this.trailsToggle.addEventListener('change', (e) => {
                this.callbacks.onTrailsToggle(e.target.checked);
            });
        }

        // Reset view
        if (this.resetViewBtn) {
            this.resetViewBtn.addEventListener('click', () => {
                this.callbacks.onViewModeChange('reset');
            });
        }
    }

    _bindKeyboard() {
        document.addEventListener('keydown', (e) => {
            if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;

            switch (e.code) {
                case 'Space':
                    e.preventDefault();
                    this.togglePlay();
                    break;
                case 'ArrowLeft':
                    e.preventDefault();
                    this.callbacks.onSkip(e.shiftKey ? -60 : -10);
                    break;
                case 'ArrowRight':
                    e.preventDefault();
                    this.callbacks.onSkip(e.shiftKey ? 60 : 10);
                    break;
                case 'BracketLeft':
                case 'Minus':
                    e.preventDefault();
                    this.decreaseSpeed();
                    break;
                case 'BracketRight':
                case 'Equal':
                    e.preventDefault();
                    this.increaseSpeed();
                    break;
                case 'KeyF':
                    e.preventDefault();
                    this.callbacks.onFullscreen();
                    break;
                case 'KeyT':
                    e.preventDefault();
                    if (this.trailsToggle) {
                        this.trailsToggle.checked = !this.trailsToggle.checked;
                        this.callbacks.onTrailsToggle(this.trailsToggle.checked);
                    }
                    break;
                case 'Escape':
                    e.preventDefault();
                    this.callbacks.onViewModeChange('reset');
                    break;
            }
        });
    }

    togglePlay() {
        if (this.isPlaying) {
            this.pause();
        } else {
            this.play();
        }
    }

    play() {
        this.isPlaying = true;
        this._updatePlayButton();
        this.callbacks.onPlay();
    }

    pause() {
        this.isPlaying = false;
        this._updatePlayButton();
        this.callbacks.onPause();
    }

    _updatePlayButton() {
        if (this.playPauseBtn) {
            this.playPauseBtn.innerHTML = this.isPlaying
                ? '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M6 4h4v16H6V4zm8 0h4v16h-4V4z"/></svg>' // Pause icon
                : '<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>';         // Play icon
            this.playPauseBtn.classList.toggle('active', this.isPlaying);
        }
    }

    setSpeed(speed) {
        this.currentSpeed = speed;
        this.callbacks.onSpeedChange(speed);

        if (this.speedSelector) {
            this.speedSelector.querySelectorAll('.speed-pill').forEach(pill => {
                pill.classList.toggle('active', parseFloat(pill.dataset.speed) === speed);
            });
        }
    }

    increaseSpeed() {
        const speeds = [0.5, 1, 2, 4, 8, 16];
        const currentIdx = speeds.indexOf(this.currentSpeed);
        if (currentIdx < speeds.length - 1) {
            this.setSpeed(speeds[currentIdx + 1]);
        }
    }

    decreaseSpeed() {
        const speeds = [0.5, 1, 2, 4, 8, 16];
        const currentIdx = speeds.indexOf(this.currentSpeed);
        if (currentIdx > 0) {
            this.setSpeed(speeds[currentIdx - 1]);
        }
    }

    setViewMode(mode) {
        this.currentViewMode = mode;
        this.viewModeButtons.forEach(btn => {
            btn.classList.toggle('active', btn.dataset.view === mode);
        });
        this.callbacks.onViewModeChange(mode);
    }

    updateTimeline(currentIdx, maxIdx, currentTime, totalTime) {
        if (this.timelineScrubber) {
            this.timelineScrubber.max = maxIdx;
            this.timelineScrubber.value = currentIdx;
        }

        if (this.timelineCurrent) {
            this.timelineCurrent.textContent = this._formatTime(currentTime);
        }

        if (this.timelineTotal) {
            this.timelineTotal.textContent = this._formatTime(totalTime);
        }

        this._updateTimelineFill();
    }

    _updateTimelineFill() {
        if (this.timelineFill && this.timelineScrubber) {
            const pct = (this.timelineScrubber.value / this.timelineScrubber.max) * 100 || 0;
            this.timelineFill.style.width = `${pct}%`;
        }
    }

    _renderTimelineMarkers() {
        if (!this.timelineContainer || !this.timelineScrubber) return;

        // Remove existing markers
        const existing = this.timelineContainer.querySelectorAll('.timeline-marker');
        existing.forEach(el => el.remove());

        const total = this.timelineScrubber.max || 10000; // Default fallback

        this.timelineMarkers.forEach(param => {
            const el = document.createElement('div');
            el.className = `timeline-marker ${param.type.toLowerCase()}`;
            el.title = `${param.label} (${this._formatTime(param.time)})`;

            const pct = (param.index / total) * 100;
            el.style.left = `${pct}%`;

            if (param.duration) {
                const durationPct = (param.durationIndex / total) * 100;
                el.style.width = `${durationPct}%`;
            }

            this.timelineContainer.appendChild(el);
        });
    }

    _formatTime(seconds) {
        if (seconds == null || isNaN(seconds)) return '0:00';
        const mins = Math.floor(seconds / 60);
        const secs = Math.floor(seconds % 60);
        return `${mins}:${secs.toString().padStart(2, '0')}`;
    }

    getSpeed() {
        return this.currentSpeed;
    }

    getTrailsEnabled() {
        return this.trailsToggle ? this.trailsToggle.checked : false;
    }
}
