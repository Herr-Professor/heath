/**
 * Timing Tower - Premium F1 Broadcast Leaderboard
 * Handles: Live timing, intervals, gaps, fastest lap, position changes, pit status
 */

import { rankDriversByProgress } from './race_order.js';

export class TimingTower {
    constructor(container) {
        this.container = container;
        this.sortMode = 'position';
        this.lastPositions = {};
        this.driverColors = {};
        this.driverTeams = {}; // Map driver -> team name/id
        this.onDriverClickCallback = null;
        this.selectedDriver = null;
        this.fastestLapDriver = null;

        // Ensure container has the right class for grid layout
        this.container.classList.add('timing-tower-grid');
    }

    setDriverColors(colorMap) {
        this.driverColors = colorMap;
    }

    setDriverTeams(teamMap) {
        this.driverTeams = teamMap;
    }

    onDriverClick(callback) {
        this.onDriverClickCallback = callback;
    }

    setSortMode(mode) {
        this.sortMode = mode;
        this.update(this.lastFrame, this.lastPrevFrame); // Re-render if data exists
    }

    selectDriver(driverId, options = {}) {
        const { scroll = true } = options;
        if (this.selectedDriver === driverId) return;
        this.selectedDriver = driverId;
        this._updateSelection(scroll);
    }

    _updateSelection(scroll = true) {
        const rows = this.container.querySelectorAll('.timing-row');
        rows.forEach(row => {
            if (row.dataset.driver === this.selectedDriver) {
                row.classList.add('is-selected');
                if (scroll) {
                    row.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                }
            } else {
                row.classList.remove('is-selected');
            }
        });
    }

    update(frame, prevFrame = null) {
        if (!frame || !frame.drivers) return;

        // Store for re-sort
        this.lastFrame = frame;
        this.lastPrevFrame = prevFrame;

        // Detect fastest lap from frame (if available) or existing logic
        if (frame.fastest_lap_driver) {
            this.fastestLapDriver = frame.fastest_lap_driver;
        } else {
            // Find fastest lap in current frame drivers if data exists
            let bestLap = Infinity;
            let bestDriver = null;
            frame.drivers.forEach(d => {
                if (d.best_lap_time && d.best_lap_time < bestLap) {
                    bestLap = d.best_lap_time;
                    bestDriver = d.driver;
                }
            });
            if (bestDriver) this.fastestLapDriver = bestDriver;
        }

        // Normalize positions from race progress to avoid unstable source ordering.
        let sorted = rankDriversByProgress(frame);
        if (this.sortMode === 'gap') {
            sorted.sort((a, b) => (a.gap_to_leader || 0) - (b.gap_to_leader || 0));
        }

        // Detect position changes
        const positionChanges = {};
        if (prevFrame) {
            const prevPositions = {};
            rankDriversByProgress(prevFrame).forEach(d => prevPositions[d.driver] = d.position);

            sorted.forEach(d => {
                const prev = prevPositions[d.driver];
                if (prev !== undefined && prev !== d.position) {
                    positionChanges[d.driver] = d.position < prev ? 'gain' : 'loss';
                }
            });
        }

        // Render Rows
        this.container.innerHTML = '';
        const header = this._createHeader();
        this.container.appendChild(header);

        sorted.forEach((driver, idx) => {
            const row = this._createRow(driver, idx, positionChanges[driver.driver]);
            this.container.appendChild(row);
        });

        // Update stored positions
        sorted.forEach(d => this.lastPositions[d.driver] = d.position);
    }

    _createHeader() {
        const header = document.createElement('div');
        header.className = 'timing-header';
        header.innerHTML = `
            <div class="col-pos">POS</div>
            <div class="col-name">DRIVER</div>
            <div class="col-tire">TIRE</div>
            <div class="col-gap">GAP</div>
            <div class="col-int">INT</div>
        `;
        return header;
    }

    _createRow(driver, idx, positionChange) {
        const row = document.createElement('div');
        row.className = 'timing-row animate-slide-in-left';
        row.style.animationDelay = `${idx * 0.02}s`;
        row.dataset.driver = driver.driver;

        // Basic State Classes
        if (driver.position === 1) row.classList.add('is-leader');
        if (driver.in_pit) row.classList.add('is-pit');
        if (driver.driver === this.selectedDriver) row.classList.add('is-selected');
        if (driver.driver === this.fastestLapDriver) row.classList.add('has-fastest-lap');
        if (driver.out_of_race) row.classList.add('is-out');

        const color = this.driverColors[driver.driver] || '#6b7280';

        // Calculations
        let gapStr = 'LEADER';
        let intervalStr = '';

        if (driver.out_of_race) {
            gapStr = 'OUT';
            intervalStr = '';
        } else if (driver.position !== 1) {
            if (driver.gap_to_leader != null) gapStr = `+${this._formatGap(driver.gap_to_leader)}`;
            if (driver.gap_ahead != null) intervalStr = `+${this._formatGap(driver.gap_ahead)}`;
        }

        // HTML Grid Construction
        row.innerHTML = `
            <!-- Position Column -->
            <div class="cell-pos">
                <span class="pos-num">${driver.position}</span>
                ${positionChange ? `<span class="pos-change ${positionChange}"></span>` : ''}
            </div>

            <!-- Team Color Stripe -->
            <div class="cell-stripe" style="background-color: ${color}"></div>

            <!-- Driver Name -->
            <div class="cell-name">
                <span class="driver-code">${driver.driver}</span>
                ${driver.in_pit ? '<span class="pit-badge">IN PIT</span>' : ''}
                ${driver.out_of_race ? '<span class="pit-badge">OUT</span>' : ''}
                ${driver.driver === this.fastestLapDriver ? '<span class="fl-badge">FL</span>' : ''}
            </div>

            <!-- Tire -->
            <div class="cell-tire">
                <div class="tire-dot ${this._getTireClass(driver.compound)}">
                    ${this._getTireLetter(driver.compound)}
                </div>
                ${driver.tire_age ? `<span class="tire-age">${driver.tire_age}L</span>` : ''}
            </div>

            <!-- Gap -->
            <div class="cell-gap ${driver.position === 1 ? 'text-highlight' : ''}">
                ${gapStr}
            </div>

            <!-- Interval -->
            <div class="cell-int">
                ${intervalStr}
            </div>
        `;

        // Interaction
        row.addEventListener('click', () => {
            this.selectedDriver = driver.driver;
            this._updateSelection();
            if (this.onDriverClickCallback) this.onDriverClickCallback(driver.driver);
        });

        return row;
    }

    _formatGap(gapValue) {
        if (gapValue == null) return '-';

        let seconds = gapValue;
        // Simple heuristic: if value > 200, assume distance (m) and convert to approx seconds
        // This is a rough fallback; ideally backend sends seconds.
        if (gapValue > 200) seconds = gapValue / 60.0; // approx 60m/s

        if (seconds < 0.01) return '0.000';
        if (seconds < 60) return seconds.toFixed(3);

        const m = Math.floor(seconds / 60);
        const s = (seconds % 60).toFixed(3);
        return `${m}:${s.padStart(6, '0')}`;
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
}
