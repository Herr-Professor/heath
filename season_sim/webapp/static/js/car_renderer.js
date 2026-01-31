/**
 * Car Renderer - F1-style car visualization
 * Handles: car sprites, team colors, position bubbles, battle indicators
 */

export class CarRenderer {
    constructor(options = {}) {
        this.settings = {
            carSize: 14,
            leaderSize: 18,
            glowRadius: 8,
            battleThreshold: 50, // meters to consider "battle"
            ...options
        };

        this.driverColors = {};
        this.driverTeams = {};
        this.lastPositions = {};
        this.history = [];
    }

    setDriverColors(colorMap) {
        this.driverColors = colorMap;
    }

    setDriverTeams(teamMap) {
        this.driverTeams = teamMap;
    }

    render(ctx, frame, transform, options = {}) {
        if (!frame || !frame.drivers || !transform) return;

        const { showTrails = false, followDriver = null } = options;

        // Draw trails if enabled
        if (showTrails && this.history.length > 1) {
            this._drawTrails(ctx, transform);
        }

        // Draw battle lines for close cars
        this._drawBattleLines(ctx, frame.drivers, transform);

        // Sort drivers by position (render leaders last so they appear on top)
        const sortedDrivers = [...frame.drivers].sort((a, b) => b.position - a.position);

        // Draw each car
        sortedDrivers.forEach(driver => {
            this._drawCar(ctx, driver, transform, {
                isFollowed: followDriver === driver.driver,
                isLeader: driver.position === 1
            });
        });

        // Update history for trails
        if (showTrails) {
            this.history.push(JSON.parse(JSON.stringify(frame)));
            if (this.history.length > 150) this.history.shift();
        } else {
            this.history = [];
        }
    }

    _drawTrails(ctx, transform) {
        ctx.save();

        this.history.forEach((frame, frameIdx) => {
            const alpha = (frameIdx / this.history.length) * 0.3;

            frame.drivers.forEach(d => {
                const [x, y] = this._worldToScreen(d, transform);
                const color = this.driverColors[d.driver] || '#888888';

                ctx.globalAlpha = alpha;
                ctx.fillStyle = color;
                ctx.beginPath();
                ctx.arc(x, y, 2, 0, Math.PI * 2);
                ctx.fill();
            });
        });

        ctx.restore();
    }

    _drawBattleLines(ctx, drivers, transform) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.lineWidth = 1;

        // Find cars that are close to each other
        for (let i = 0; i < drivers.length; i++) {
            for (let j = i + 1; j < drivers.length; j++) {
                const d1 = drivers[i];
                const d2 = drivers[j];

                // Check if positions are adjacent
                if (Math.abs(d1.position - d2.position) !== 1) continue;

                // Check gap
                const gap = Math.abs((d1.gap_to_leader || 0) - (d2.gap_to_leader || 0));
                if (gap > this.settings.battleThreshold) continue;

                const [x1, y1] = this._worldToScreen(d1, transform);
                const [x2, y2] = this._worldToScreen(d2, transform);

                // Battle connection line
                const gradient = ctx.createLinearGradient(x1, y1, x2, y2);
                gradient.addColorStop(0, this.driverColors[d1.driver] || '#888');
                gradient.addColorStop(1, this.driverColors[d2.driver] || '#888');

                ctx.strokeStyle = gradient;
                ctx.globalAlpha = 0.5;
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();
            }
        }

        ctx.restore();
    }

    _drawCar(ctx, driver, transform, options = {}) {
        const { isFollowed = false, isLeader = false } = options;
        const [x, y] = this._worldToScreen(driver, transform);
        const color = this.driverColors[driver.driver] || '#888888';
        const size = isLeader ? this.settings.leaderSize : this.settings.carSize;

        ctx.save();

        // Calculate rotation from position delta (if available from history)
        let rotation = 0;
        if (this.history.length > 0) {
            const lastFrame = this.history[this.history.length - 1];
            const lastDriver = lastFrame.drivers.find(d => d.driver === driver.driver);
            if (lastDriver) {
                const [lastX, lastY] = this._worldToScreen(lastDriver, transform);
                if (Math.hypot(x - lastX, y - lastY) > 0.5) {
                    rotation = Math.atan2(y - lastY, x - lastX);
                }
            }
        }

        ctx.translate(x, y);
        ctx.rotate(rotation);

        // Outer glow
        const glowSize = size + this.settings.glowRadius;
        const gradient = ctx.createRadialGradient(0, 0, size * 0.5, 0, 0, glowSize);
        gradient.addColorStop(0, color);
        gradient.addColorStop(0.5, this._hexToRgba(color, 0.4));
        gradient.addColorStop(1, this._hexToRgba(color, 0));

        ctx.fillStyle = gradient;
        ctx.beginPath();
        ctx.arc(0, 0, glowSize, 0, Math.PI * 2);
        ctx.fill();

        // Followed driver extra glow
        if (isFollowed) {
            ctx.strokeStyle = '#ffffff';
            ctx.lineWidth = 2;
            ctx.setLineDash([4, 4]);
            ctx.beginPath();
            ctx.arc(0, 0, size + 4, 0, Math.PI * 2);
            ctx.stroke();
            ctx.setLineDash([]);
        }

        // Car shape (arrow/chevron pointing right)
        this._drawCarShape(ctx, size, color, isLeader);

        // DRS indicator
        if (driver.drs_available) {
            this._drawDRSIndicator(ctx, size);
        }

        ctx.restore();

        // Draw labels outside rotation
        this._drawCarLabel(ctx, x, y, driver, size);

        // Draw pit badge if in pit
        if (driver.in_pit) {
            this._drawPitBadge(ctx, x, y, size);
        }

        // Draw tire indicator
        this._drawTireIndicator(ctx, x, y, driver.compound, size);
    }

    _drawCarShape(ctx, size, color, isLeader) {
        // Arrow/chevron shape
        ctx.fillStyle = color;
        ctx.strokeStyle = '#000000';
        ctx.lineWidth = 1.5;

        ctx.beginPath();
        // Arrow pointing right
        ctx.moveTo(size * 0.6, 0);           // Tip
        ctx.lineTo(-size * 0.4, -size * 0.5); // Top left
        ctx.lineTo(-size * 0.2, 0);           // Back indent
        ctx.lineTo(-size * 0.4, size * 0.5);  // Bottom left
        ctx.closePath();

        ctx.fill();
        ctx.stroke();

        // Leader crown/highlight
        if (isLeader) {
            ctx.strokeStyle = '#ffd700';
            ctx.lineWidth = 2;
            ctx.stroke();
        }
    }

    _drawDRSIndicator(ctx, size) {
        ctx.fillStyle = '#00d4ff';
        ctx.beginPath();
        ctx.arc(0, -size * 0.8, 3, 0, Math.PI * 2);
        ctx.fill();
    }

    _drawCarLabel(ctx, x, y, driver, size) {
        ctx.save();

        // Position badge
        const posX = x + size + 6;
        const posY = y - 4;

        // Background
        ctx.fillStyle = 'rgba(0, 0, 0, 0.7)';
        ctx.beginPath();
        ctx.roundRect(posX - 2, posY - 10, 40, 14, 3);
        ctx.fill();

        // Driver abbreviation
        const color = this.driverColors[driver.driver] || '#ffffff';
        ctx.fillStyle = color;
        ctx.font = 'bold 10px Rajdhani, sans-serif';
        ctx.textAlign = 'left';
        ctx.fillText(driver.driver, posX, posY);

        ctx.restore();
    }

    _drawPitBadge(ctx, x, y, size) {
        ctx.save();

        const badgeX = x - size - 8;
        const badgeY = y - size - 8;

        ctx.fillStyle = '#ffd100';
        ctx.beginPath();
        ctx.roundRect(badgeX - 12, badgeY - 6, 24, 12, 3);
        ctx.fill();

        ctx.fillStyle = '#000000';
        ctx.font = 'bold 8px Rajdhani, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('PIT', badgeX, badgeY + 3);

        ctx.restore();
    }

    _drawTireIndicator(ctx, x, y, compound, size) {
        if (!compound) return;

        ctx.save();

        const tireColors = {
            'SOFT': '#ff3333',
            'MEDIUM': '#ffd700',
            'HARD': '#f0f0f0',
            'INTERMEDIATE': '#43b02a',
            'WET': '#0067ad'
        };

        const color = tireColors[compound.toUpperCase()] || '#888888';
        const tireX = x - size - 4;
        const tireY = y + size / 2;

        ctx.fillStyle = color;
        ctx.beginPath();
        ctx.arc(tireX, tireY, 4, 0, Math.PI * 2);
        ctx.fill();

        ctx.strokeStyle = '#000000';
        ctx.lineWidth = 1;
        ctx.stroke();

        ctx.restore();
    }

    _worldToScreen(driver, transform) {
        if (!transform) return [0, 0];
        const { minX, maxY, scale, offsetX, offsetY } = transform;
        return [
            offsetX + (driver.x - minX) * scale,
            offsetY + (maxY - driver.y) * scale
        ];
    }

    _hexToRgba(hex, alpha) {
        const r = parseInt(hex.slice(1, 3), 16);
        const g = parseInt(hex.slice(3, 5), 16);
        const b = parseInt(hex.slice(5, 7), 16);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }

    /**
     * Get screen position for a driver (used for camera following)
     */
    getDriverScreenPosition(driver, transform) {
        return this._worldToScreen(driver, transform);
    }
}

// Canvas roundRect polyfill
if (!CanvasRenderingContext2D.prototype.roundRect) {
    CanvasRenderingContext2D.prototype.roundRect = function (x, y, w, h, r) {
        if (w < 2 * r) r = w / 2;
        if (h < 2 * r) r = h / 2;
        this.moveTo(x + r, y);
        this.arcTo(x + w, y, x + w, y + h, r);
        this.arcTo(x + w, y + h, x, y + h, r);
        this.arcTo(x, y + h, x, y, r);
        this.arcTo(x, y, x + w, y, r);
        this.closePath();
    };
}
