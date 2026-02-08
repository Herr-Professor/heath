/**
 * Telemetry Panel - Premium F1 Broadcast Telemetry
 * Handles: Driver stats, speed gauges, tire analysis, and battle context
 */

import { rankDriversByProgress } from './race_order.js';

export class TelemetryPanel {
    constructor(container) {
        this.container = container;
        this.driverColors = {};
        this.lastFrameData = {};
        this.trackLength = 5500;
        this.trackDirection = 1;
        this.lastSpeeds = {};
        this.rawSpeedHistory = [];
        this.speedScale = 1;
        this.throttleHistory = {}; // Simulation state

        // Ensure container has grid class
        this.container.classList.add('telemetry-grid');
    }

    setDriverColors(colorMap) {
        this.driverColors = colorMap;
    }

    setTrackDirection(direction) {
        const dir = Number(direction);
        this.trackDirection = dir < 0 ? -1 : 1;
    }

    update(frame, prevFrame = null) {
        if (!frame || !frame.drivers) return;
        if (frame.track_length) this.trackLength = frame.track_length;
        if (frame.track_length_m) this.trackLength = frame.track_length_m;

        // Normalize positions from race progress and show top 3.
        const focusDrivers = rankDriversByProgress(frame)
            .filter(d => !d.out_of_race && !d.in_pit)
            .slice(0, 3);

        this.container.innerHTML = '';

        focusDrivers.forEach((driver, idx) => {
            const card = this._createTelemetryCard(driver, frame, prevFrame);
            this.container.appendChild(card);
        });

        this.lastFrameData = frame;
    }

    _createTelemetryCard(driver, frame, prevFrame) {
        const card = document.createElement('div');
        card.className = 'telemetry-card animate-slide-up';

        const color = this.driverColors[driver.driver] || '#888';
        const prevSpeed = this.lastSpeeds[driver.driver] || 0;
        const speed = this._calculateSpeed(driver, frame, prevFrame);
        const gear = this._estimateGear(speed);
        const rpm = this._estimateRPM(speed, gear);
        const { throttle, brake } = this._simulateInputs(speed, prevSpeed, prevFrame);

        // Tire Stats
        const stint = driver.stint || 1;
        const lapsOld = Math.max(0, frame.lap - (stint * 12)); // Sim logic
        const wear = Math.min(100, (lapsOld / 30) * 100); // 30 lap life sim
        const wearColor = wear > 70 ? 'var(--accent-red)' : wear > 40 ? 'var(--accent-yellow)' : 'var(--accent-green)';

        card.innerHTML = `
            <!-- Header with Team Color -->
            <div class="telemetry-header">
                <div class="telemetry-pos-badge" style="background: ${color}">${driver.position}</div>
                <div class="telemetry-name">
                    <span class="t-name">${driver.driver}</span>
                    <span class="t-team" style="color:${color}">TEAM</span>
                </div>
                <div class="telemetry-lap">LAP ${frame.lap}</div>
            </div>

            <!-- Main Data Grid -->
            <div class="telemetry-body">
                
                <!-- Speed Gauge Section -->
                <div class="telemetry-gauge-box">
                    <div class="gauge-value">${Math.round(speed)}</div>
                    <div class="gauge-unit">KM/H</div>
                    <div class="gear-badge">${gear}</div>
                    
                    <!-- RPM Bar -->
                    <div class="rpm-bar-container">
                        <div class="rpm-bar" style="width: ${(rpm / 12000) * 100}%; background: ${rpm > 11000 ? 'var(--accent-red)' : 'var(--accent-cyan)'}"></div>
                    </div>
                </div>

                <!-- Inputs (Throttle/Brake) -->
                <div class="telemetry-inputs">
                    <div class="input-col">
                        <div class="input-bar-bg">
                            <div class="input-bar throttle" style="height: ${throttle}%"></div>
                        </div>
                        <span class="input-label">THR</span>
                    </div>
                    <div class="input-col">
                        <div class="input-bar-bg">
                            <div class="input-bar brake" style="height: ${brake}%"></div>
                        </div>
                        <span class="input-label">BRK</span>
                    </div>
                </div>

                <!-- Tire Info -->
                <div class="telemetry-tire-box">
                    <div class="tire-graphic-container">
                        <svg viewBox="0 0 36 36" class="tire-chart">
                            <path d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" fill="none" stroke="#333" stroke-width="3" />
                            <path d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831" fill="none" stroke="${wearColor}" stroke-width="3" stroke-dasharray="${100 - wear}, 100" />
                        </svg>
                        <div class="tire-letter ${this._getTireClass(driver.compound)}">
                            ${this._getTireLetter(driver.compound)}
                        </div>
                    </div>
                    <div class="tire-details">
                        <div class="tire-age">${lapsOld} LAPS</div>
                        <div class="tire-status" style="color:${wearColor}">${100 - Math.round(wear)}%</div>
                    </div>
                </div>
            </div>

            <!-- Gaps Footer -->
            <div class="telemetry-footer">
                <div class="gap-item">
                    <span class="gap-label">LEADER</span>
                    <span class="gap-value">${driver.position === 1 ? '-' : `+${this._formatGap(driver.gap_to_leader)}`}</span>
                </div>
                <div class="gap-item">
                    <span class="gap-label">INTERVAL</span>
                    <span class="gap-value">${driver.gap_ahead ? `+${this._formatGap(driver.gap_ahead)}` : '-'}</span>
                </div>
            </div>
        `;

        return card;
    }

    _calculateSpeed(driver, frame, prevFrame) {
        if (driver.in_pit || driver.out_of_race) {
            this.lastSpeeds[driver.driver] = 0;
            return 0;
        }
        if (!prevFrame || !prevFrame.drivers) return this.lastSpeeds[driver.driver] || 0;

        const prevDriver = prevFrame.drivers.find(d => d.driver === driver.driver);
        if (!prevDriver) return this.lastSpeeds[driver.driver] || 0;

        const dt = frame.t - prevFrame.t;
        if (dt <= 0 || dt > 2) return this.lastSpeeds[driver.driver] || 0;

        const trackLen = Number.isFinite(this.trackLength) && this.trackLength > 0 ? this.trackLength : 5000;
        let ds = NaN;
        if (Number.isFinite(driver.total_distance) && Number.isFinite(prevDriver.total_distance)) {
            ds = driver.total_distance - prevDriver.total_distance;
        } else if (Number.isFinite(driver.s) && Number.isFinite(prevDriver.s)) {
            ds = driver.s - prevDriver.s;
            const wrapThreshold = trackLen * 0.5;
            if (ds > wrapThreshold) ds -= trackLen;
            if (ds < -wrapThreshold) ds += trackLen;
        }

        // Some datasets encode increasing/decreasing track-s depending on direction.
        ds *= this.trackDirection;
        if (ds < 0) ds = Math.abs(ds);

        if (!Number.isFinite(ds)) return this.lastSpeeds[driver.driver] || 0;

        const rawSpeed = (ds / dt) * 3.6;
        if (!Number.isFinite(rawSpeed) || rawSpeed < 0) return this.lastSpeeds[driver.driver] || 0;

        this._recordRawSpeed(rawSpeed);
        const normalizedSpeed = this._normalizeRawSpeed(rawSpeed);
        const lastSpeed = this.lastSpeeds[driver.driver] || normalizedSpeed;
        const smoothed = lastSpeed * 0.6 + normalizedSpeed * 0.4;
        const speedKmh = Math.max(0, Math.min(380, smoothed));

        this.lastSpeeds[driver.driver] = speedKmh;
        return speedKmh;
    }

    _estimateGear(speed) {
        if (speed < 60) return 1;
        if (speed < 100) return 2;
        if (speed < 140) return 3;
        if (speed < 180) return 4;
        if (speed < 230) return 5;
        if (speed < 280) return 6;
        if (speed < 310) return 7;
        return 8;
    }

    _estimateRPM(speed, gear) {
        // Crude simulation of RPM curve based on speed/gear
        const maxSpeedInGear = [60, 100, 140, 180, 230, 280, 310, 360];
        const minSpeedInGear = [0, 60, 100, 140, 180, 230, 280, 310];

        const min = minSpeedInGear[gear - 1];
        const max = maxSpeedInGear[gear - 1];
        const range = max - min;
        const offset = speed - min;

        const baseRPM = 4000;
        const peakRPM = 12000;

        return baseRPM + (Math.max(0, Math.min(1, offset / range)) * (peakRPM - baseRPM));
    }

    _simulateInputs(speed, prevSpeed, prevFrame) {
        // Heuristic: accelerating if speed increased, braking if decreased
        // This is purely visual simulation as we lack raw telemetry
        if (!prevFrame) return { throttle: 0, brake: 0 };

        const delta = speed - prevSpeed;

        let throttle = 0;
        let brake = 0;

        if (delta > 0.5) {
            throttle = Math.min(100, delta * 20 + 20); // Scale acceleration to 20-100%
            brake = 0;
        } else if (delta < -0.5) {
            throttle = 0;
            brake = Math.min(100, Math.abs(delta) * 30 + 10);
        } else {
            // Coasting or constant speed
            throttle = speed > 250 ? 100 : 50;
            brake = 0;
        }

        return { throttle, brake };
    }

    _recordRawSpeed(rawSpeed) {
        if (!Number.isFinite(rawSpeed) || rawSpeed <= 0) return;
        this.rawSpeedHistory.push(rawSpeed);
        if (this.rawSpeedHistory.length > 180) {
            this.rawSpeedHistory.shift();
        }
    }

    _normalizeRawSpeed(rawSpeed) {
        if (this.rawSpeedHistory.length < 12) {
            return rawSpeed;
        }

        const sorted = [...this.rawSpeedHistory].sort((a, b) => a - b);
        const idx = Math.floor((sorted.length - 1) * 0.95);
        const p95 = sorted[idx] || rawSpeed;
        const targetTopSpeed = 320;
        const desiredScale = p95 > 420 ? (p95 / targetTopSpeed) : 1;

        this.speedScale = this.speedScale * 0.85 + desiredScale * 0.15;
        if (this.speedScale < 1) this.speedScale = 1;

        return rawSpeed / this.speedScale;
    }

    _formatGap(gapValue) {
        if (gapValue == null) return '-';
        let seconds = gapValue > 200 ? gapValue / 60 : gapValue;
        if (seconds < 60) return seconds.toFixed(1) + 's';
        return '+1L'; // Simplify for telemetry card
    }

    _getTireClass(compound) {
        if (!compound) return 'tire-medium';
        const c = compound.toLowerCase();
        if (c.includes('soft')) return 'tire-soft';
        if (c.includes('hard')) return 'tire-hard';
        if (c.includes('inter')) return 'tire-inter';
        if (c.includes('wet')) return 'tire-wet';
        return 'tire-medium';
    }

    _getTireLetter(compound) {
        if (!compound) return 'M';
        const c = compound.toUpperCase();
        if (c.includes('SOFT')) return 'S';
        if (c.includes('HARD')) return 'H';
        if (c.includes('INTER')) return 'I';
        if (c.includes('WET')) return 'W';
        return 'M';
    }

    _hexToRgba(hex, alpha) {
        if (!hex || !hex.startsWith('#')) return `rgba(128, 128, 128, ${alpha})`;
        const r = parseInt(hex.slice(1, 3), 16);
        const g = parseInt(hex.slice(3, 5), 16);
        const b = parseInt(hex.slice(5, 7), 16);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }
}
