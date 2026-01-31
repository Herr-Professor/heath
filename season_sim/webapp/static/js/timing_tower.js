/**
 * Timing Tower - F1-style leaderboard display
 * Handles: position display, gap calculations, animations
 */

export class TimingTower {
    constructor(container) {
        this.container = container;
        this.sortMode = 'position';
        this.lastPositions = {};
        this.driverColors = {};
        this.onDriverClickCallback = null;
        this.selectedDriver = null;
    }

    setDriverColors(colorMap) {
        this.driverColors = colorMap;
    }

    onDriverClick(callback) {
        this.onDriverClickCallback = callback;
    }

    setSortMode(mode) {
        this.sortMode = mode;
    }

    selectDriver(driverId) {
        this.selectedDriver = driverId;
        this._updateSelection();
    }

    _updateSelection() {
        const rows = this.container.querySelectorAll('.timing-row');
        rows.forEach(row => {
            if (row.dataset.driver === this.selectedDriver) {
                row.classList.add('is-selected');
            } else {
                row.classList.remove('is-selected');
            }
        });
    }

    update(frame, prevFrame = null) {
        if (!frame || !frame.drivers) return;

        // Sort drivers
        let sorted = [...frame.drivers];
        if (this.sortMode === 'gap') {
            sorted.sort((a, b) => (b.gap_to_leader || 0) - (a.gap_to_leader || 0));
        } else {
            sorted.sort((a, b) => a.position - b.position);
        }

        // Detect position changes
        const positionChanges = {};
        if (prevFrame) {
            const prevPositions = {};
            prevFrame.drivers.forEach(d => prevPositions[d.driver] = d.position);

            sorted.forEach(d => {
                const prev = prevPositions[d.driver];
                if (prev !== undefined && prev !== d.position) {
                    positionChanges[d.driver] = d.position < prev ? 'gain' : 'loss';
                }
            });
        }

        // Build HTML
        this.container.innerHTML = '';

        sorted.forEach((driver, idx) => {
            const row = this._createRow(driver, idx, positionChanges[driver.driver]);
            this.container.appendChild(row);
        });

        // Update stored positions
        sorted.forEach(d => this.lastPositions[d.driver] = d.position);
    }

    _createRow(driver, idx, positionChange) {
        const row = document.createElement('div');
        row.className = 'timing-row';
        row.dataset.driver = driver.driver;

        // Position change animation
        if (positionChange === 'gain') {
            row.classList.add('position-gain');
        } else if (positionChange === 'loss') {
            row.classList.add('position-loss');
        }

        // Leader styling
        if (driver.position === 1) {
            row.classList.add('is-leader');
        }

        // Pit status
        if (driver.in_pit) {
            row.classList.add('is-pit');
        }

        // Selected driver
        if (driver.driver === this.selectedDriver) {
            row.classList.add('is-selected');
        }

        const color = this.driverColors[driver.driver] || '#6b7280';

        // Gap display
        let gapStr = 'LEADER';
        if (driver.position !== 1) {
            if (driver.gap_to_leader != null) {
                gapStr = `+${this._formatGap(driver.gap_to_leader)}`;
            } else if (driver.gap_ahead != null) {
                gapStr = `+${this._formatGap(driver.gap_ahead)}`;
            }
        }

        // Interval display
        let intervalStr = '';
        if (driver.position !== 1 && driver.gap_ahead != null) {
            intervalStr = `+${this._formatGap(driver.gap_ahead)}`;
        }

        // Tire compound
        const tireClass = this._getTireClass(driver.compound);
        const tireLetter = this._getTireLetter(driver.compound);

        row.innerHTML = `
      <div class="timing-position">${driver.position}</div>
      <div class="timing-team-bar" style="background: ${color}"></div>
      <div class="timing-driver" style="color: ${color}">
        ${driver.driver}
        ${driver.in_pit ? '<span class="badge badge-pit" style="margin-left: 4px; font-size: 8px;">PIT</span>' : ''}
      </div>
      <div class="timing-gap ${driver.position === 1 ? 'is-leader' : ''}">${gapStr}</div>
      <div class="timing-interval">${intervalStr}</div>
      <div class="tire-indicator ${tireClass}">${tireLetter}</div>
    `;

        // Click handler
        row.addEventListener('click', () => {
            this.selectedDriver = driver.driver;
            this._updateSelection();
            if (this.onDriverClickCallback) {
                this.onDriverClickCallback(driver.driver);
            }
        });

        return row;
    }

    _formatGap(meters) {
        // Convert meters to approximate seconds (assuming ~300 km/h average)
        // This is a rough estimate; real implementation would use actual timing
        const seconds = meters / 83.3; // ~300 km/h = 83.3 m/s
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
}
