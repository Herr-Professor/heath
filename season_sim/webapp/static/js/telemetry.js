/**
 * Telemetry Panel - Driver telemetry display
 * Handles: speed, lap times, tire wear, fuel load displays
 */

export class TelemetryPanel {
    constructor(container) {
        this.container = container;
        this.cards = [];
        this.driverColors = {};
        this.lastFrameData = {};
    }

    setDriverColors(colorMap) {
        this.driverColors = colorMap;
    }

    update(frame, prevFrame = null) {
        if (!frame || !frame.drivers) return;

        // Sort by position and take top 3
        const sorted = [...frame.drivers].sort((a, b) => a.position - b.position);
        const top3 = sorted.slice(0, 3);

        top3.forEach((driver, idx) => {
            this._updateCard(idx + 1, driver, frame, prevFrame);
        });

        this.lastFrameData = frame;
    }

    _updateCard(slot, driver, frame, prevFrame) {
        const card = document.getElementById(`telemetry-${slot}`);
        if (!card) return;

        const color = this.driverColors[driver.driver] || '#6b7280';

        // Update header
        const header = card.querySelector('.telemetry-card-header');
        if (header) {
            header.style.background = `linear-gradient(90deg, ${this._hexToRgba(color, 0.3)} 0%, var(--bg-secondary) 100%)`;
        }

        const position = card.querySelector('.telemetry-position');
        if (position) position.textContent = `P${driver.position}`;

        const name = card.querySelector('.telemetry-driver-name');
        if (name) {
            name.textContent = driver.driver;
            name.style.color = color;
        }

        // Update tire
        const tire = card.querySelector('.tire-indicator');
        if (tire) {
            tire.className = `tire-indicator ${this._getTireClass(driver.compound)}`;
            tire.textContent = this._getTireLetter(driver.compound);
        }

        const tireAge = card.querySelector('.tire-age');
        if (tireAge) {
            const stint = driver.stint || 1;
            const estimatedLaps = Math.max(0, frame.lap - (stint * 10)); // Rough estimate
            tireAge.textContent = `${estimatedLaps} laps`;
        }

        // Update stats
        const stats = card.querySelectorAll('.telemetry-stat-value');
        if (stats.length >= 4) {
            // Speed (estimated from position change)
            const speed = this._calculateSpeed(driver, frame, prevFrame);
            stats[0].textContent = speed ? `${Math.round(speed)} km/h` : '--- km/h';

            // Gap to leader
            if (driver.position === 1) {
                stats[1].textContent = 'Leader';
                stats[1].style.color = '#e10600';
            } else if (driver.gap_to_leader != null) {
                stats[1].textContent = `+${this._formatGap(driver.gap_to_leader)}`;
                stats[1].style.color = '';
            } else {
                stats[1].textContent = '---';
            }

            // Interval
            if (driver.gap_ahead != null) {
                stats[2].textContent = `+${this._formatGap(driver.gap_ahead)}`;
            } else {
                stats[2].textContent = '---';
            }

            // Current lap
            stats[3].textContent = `Lap ${frame.lap}`;
        }
    }

    _calculateSpeed(driver, frame, prevFrame) {
        if (!prevFrame || !prevFrame.drivers) return null;

        const prevDriver = prevFrame.drivers.find(d => d.driver === driver.driver);
        if (!prevDriver) return null;

        const dt = frame.t - prevFrame.t;
        if (dt <= 0 || dt > 2) return null; // Skip if time delta is unreasonable

        let ds = driver.s - prevDriver.s;

        // Handle lap wrap-around (track length ~5-6km)
        const trackLength = 5500; // Approximate track length in meters
        if (ds < -trackLength * 0.5) {
            ds += trackLength;
        } else if (ds < 0) {
            // Car went backwards slightly or pit lane, skip
            return null;
        }

        // If distance is too large, likely a data issue
        if (ds > trackLength * 0.5) return null;

        const speedMs = ds / dt;
        const speedKmh = speedMs * 3.6;

        // Clamp to realistic F1 speeds (50-370 km/h)
        if (speedKmh < 50 || speedKmh > 370) return null;

        return speedKmh;
    }

    _formatGap(meters) {
        const seconds = meters / 83.3; // Rough conversion
        if (seconds < 1) {
            return `${(seconds * 1000).toFixed(0)}ms`;
        } else if (seconds < 60) {
            return `${seconds.toFixed(1)}s`;
        } else {
            const mins = Math.floor(seconds / 60);
            const secs = (seconds % 60).toFixed(0);
            return `${mins}:${secs.padStart(2, '0')}`;
        }
    }

    _getTireClass(compound) {
        if (!compound) return 'tire-medium';
        const c = compound.toUpperCase();
        if (c === 'SOFT') return 'tire-soft';
        if (c === 'MEDIUM') return 'tire-medium';
        if (c === 'HARD') return 'tire-hard';
        if (c === 'INTERMEDIATE') return 'tire-inter';
        if (c === 'WET') return 'tire-wet';
        return 'tire-medium';
    }

    _getTireLetter(compound) {
        if (!compound) return 'M';
        const c = compound.toUpperCase();
        if (c === 'SOFT') return 'S';
        if (c === 'MEDIUM') return 'M';
        if (c === 'HARD') return 'H';
        if (c === 'INTERMEDIATE') return 'I';
        if (c === 'WET') return 'W';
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
