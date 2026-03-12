/**
 * Car Renderer - Premium F1 Broadcast Quality Car Visualization
 * Handles: F1 car silhouettes, position bubbles, team colors, battle indicators
 */

export class CarRenderer {
    constructor(options = {}) {
        this.settings = {
            // Car dimensions
            carLength: 16,
            carWidth: 7,
            leaderScale: 1.2,

            // Visual effects
            glowRadius: 12,
            battleThreshold: 50,
            drsGlowSize: 4,

            // Colors
            positionBubbleSize: 14,
            labelOffset: 22,

            ...options
        };

        this.driverColors = {};
        this.driverTeams = {};
        this.lastPositions = {};
        this.history = [];
        this.animationFrame = 0;
        this.labelRects = [];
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
        this.animationFrame++;

        // Draw trails if enabled
        if (showTrails && this.history.length > 1) {
            this._drawTrails(ctx, transform);
        }

        const prevPositions = this.lastPositions || {};

        // Reset label layout for this frame
        this.labelRects = [];

        // Draw battle indicators for close cars
        this._drawBattleIndicators(ctx, frame.drivers, transform);

        // Sort drivers by position (render leaders last so they appear on top)
        const sortedDrivers = [...frame.drivers].sort((a, b) => b.position - a.position);

        // Draw each car
        sortedDrivers.forEach(driver => {
            this._drawCar(ctx, driver, transform, {
                isFollowed: followDriver === driver.driver,
                isLeader: driver.position === 1,
                isPodium: driver.position <= 3,
                prevPositions
            });
        });

        // Update history for trails
        if (showTrails) {
            this.history.push(JSON.parse(JSON.stringify(frame)));
            if (this.history.length > 150) this.history.shift();
        } else {
            this.history = [];
        }

        // Update last positions for smooth rotation even when trails are off
        this.lastPositions = {};
        frame.drivers.forEach(d => {
            this.lastPositions[d.driver] = { x: d.x, y: d.y, screen: Boolean(d.screen) };
        });
    }

    _drawTrails(ctx, transform) {
        ctx.save();

        this.history.forEach((frame, frameIdx) => {
            const alpha = (frameIdx / this.history.length) * 0.4;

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

    _drawBattleIndicators(ctx, drivers, transform) {
        ctx.save();

        // Find cars that are battling (within DRS range)
        for (let i = 0; i < drivers.length; i++) {
            for (let j = i + 1; j < drivers.length; j++) {
                const d1 = drivers[i];
                const d2 = drivers[j];

                // Check if positions are adjacent
                if (Math.abs(d1.position - d2.position) !== 1) continue;

                // Check gap (in meters or converted)
                const gap = Math.abs((d1.gap_to_leader || 0) - (d2.gap_to_leader || 0));
                if (gap > this.settings.battleThreshold) continue;

                const [x1, y1] = this._worldToScreen(d1, transform);
                const [x2, y2] = this._worldToScreen(d2, transform);

                // Pulsing battle connection
                const pulse = Math.sin(this.animationFrame * 0.1) * 0.3 + 0.5;

                // Gradient battle line
                const gradient = ctx.createLinearGradient(x1, y1, x2, y2);
                gradient.addColorStop(0, this._hexToRgba(this.driverColors[d1.driver] || '#ff8000', pulse));
                gradient.addColorStop(0.5, `rgba(255, 128, 0, ${pulse * 0.8})`);
                gradient.addColorStop(1, this._hexToRgba(this.driverColors[d2.driver] || '#ff8000', pulse));

                ctx.strokeStyle = gradient;
                ctx.lineWidth = 2;
                ctx.setLineDash([6, 4]);
                ctx.beginPath();
                ctx.moveTo(x1, y1);
                ctx.lineTo(x2, y2);
                ctx.stroke();

                // Battle glow effect
                ctx.shadowColor = '#ff8000';
                ctx.shadowBlur = 10;
                ctx.stroke();
                ctx.shadowBlur = 0;
            }
        }

        ctx.setLineDash([]);
        ctx.restore();
    }

    _drawCar(ctx, driver, transform, options = {}) {
        const { isFollowed = false, isLeader = false, isPodium = false, prevPositions = {} } = options;
        const [x, y] = this._worldToScreen(driver, transform);
        const color = this.driverColors[driver.driver] || '#888888';

        const scale = isLeader ? this.settings.leaderScale : 1;
        const size = this.settings.carLength * scale;
        const width = this.settings.carWidth * scale;

        ctx.save();

        // Calculate rotation from previous position (screen-space)
        let rotation = 0;
        const lastPos = prevPositions[driver.driver];
        if (lastPos) {
            const [lastX, lastY] = this._worldToScreen(lastPos, transform);
            if (Math.hypot(x - lastX, y - lastY) > 0.5) {
                rotation = Math.atan2(y - lastY, x - lastX);
            }
        }

        ctx.translate(x, y);
        ctx.rotate(rotation);

        // Highlight for followed driver
        if (isFollowed) {
            ctx.shadowColor = '#ffffff';
            ctx.shadowBlur = 15;
            ctx.strokeStyle = '#ffffff';
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(0, 0, size * 1.5, 0, Math.PI * 2);
            ctx.stroke();
            ctx.shadowBlur = 0;
        }

        // Draw Car Body (F1 Shape)
        this._drawDetailedCar(ctx, size, width, color, driver.drs_available);

        ctx.restore();

        // Draw HUD elements (labels, bubbles) - specific to broadcast view
        // We draw these *after* restore() so they don't rotate with the car
        this._drawDriverHUD(ctx, x, y, driver, color, isLeader);
    }

    _drawDetailedCar(ctx, length, width, color, drsActive) {
        const halfLen = length / 2;
        const halfWidth = width / 2;

        // Shadow
        ctx.fillStyle = 'rgba(0,0,0,0.5)';
        ctx.beginPath();
        ctx.ellipse(0, 2, halfLen + 2, halfWidth + 2, 0, 0, Math.PI * 2);
        ctx.fill();

        // Main Body (Nose to Tail)
        ctx.fillStyle = color;
        ctx.beginPath();

        // Nose cone
        ctx.moveTo(halfLen, 0);
        ctx.bezierCurveTo(halfLen * 0.5, -halfWidth * 0.5, halfLen * 0.2, -halfWidth, -halfLen * 0.4, -halfWidth); // Right side
        ctx.lineTo(-halfLen, -halfWidth); // Rear Right
        ctx.lineTo(-halfLen, halfWidth);  // Rear Left
        ctx.bezierCurveTo(-halfLen * 0.4, halfWidth, halfLen * 0.2, halfWidth, halfLen * 0.5, halfWidth * 0.5); // Left side

        ctx.closePath();
        ctx.fill();

        // Cockpit (Halo/Driver area)
        ctx.fillStyle = '#111';
        ctx.beginPath();
        ctx.ellipse(-length * 0.1, 0, length * 0.15, width * 0.3, 0, 0, Math.PI * 2);
        ctx.fill();

        // Front Wing
        ctx.fillStyle = color; // Or carbon?
        ctx.fillRect(halfLen - 2, -halfWidth - 1, 2, width + 2);

        // Rear Wing
        ctx.fillStyle = drsActive ? '#00d4ff' : color; // DRS highlight color
        if (drsActive) {
            ctx.shadowColor = '#00d4ff';
            ctx.shadowBlur = 8;
        }
        ctx.fillRect(-halfLen - 2, -halfWidth - 1, 3, width + 2);
        ctx.shadowBlur = 0;

        // Tires
        ctx.fillStyle = '#1a1a1a';
        const wheelLen = length * 0.25;
        const wheelWidth = width * 0.4;
        const wheelOffsetX = halfLen * 0.6;
        const wheelOffsetY = halfWidth + 1;

        // Front Tires
        ctx.fillRect(wheelOffsetX - wheelLen, -wheelOffsetY - wheelWidth, wheelLen, wheelWidth);
        ctx.fillRect(wheelOffsetX - wheelLen, wheelOffsetY, wheelLen, wheelWidth);

        // Rear Tires
        ctx.fillRect(-halfLen, -wheelOffsetY - wheelWidth, wheelLen, wheelWidth);
        ctx.fillRect(-halfLen, wheelOffsetY, wheelLen, wheelWidth);
    }

    _drawDriverHUD(ctx, x, y, driver, color, isLeader) {
        // Offset for labels
        const labelX = x + this.settings.labelOffset;
        const labelY = y - this.settings.labelOffset;

        // 1. Position Bubble (Teardrop shape or Circle)
        const bubbleSize = this.settings.positionBubbleSize;

        ctx.save();

        // Leader crown effect
        if (isLeader) {
            ctx.shadowColor = '#ffd100';
            ctx.shadowBlur = 10;
        }

        ctx.fillStyle = color; // Team color bg
        ctx.beginPath();
        ctx.arc(x - 12, y - 12, bubbleSize / 2, 0, Math.PI * 2);
        ctx.fill();

        // Position Number
        ctx.fillStyle = '#ffffff'; // White text
        ctx.font = "bold 9px 'Titillium Web', sans-serif";
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.shadowBlur = 0;
        ctx.fillText(driver.position, x - 12, y - 11);

        // 2. Name Tag (F1 Broadcast Style)
        // Only show name tags for top 10 or followed/leaders to reduce clutter? 
        // Or show abbreviated everywhere.

        ctx.font = "bold 10px 'Titillium Web', sans-serif";
        const textMetrics = ctx.measureText(driver.driver);
        const textWidth = textMetrics.width;
        const boxWidth = textWidth + 12;
        const boxHeight = 14;

        // Name Box Background
        ctx.fillStyle = 'rgba(10, 12, 16, 0.85)';
        ctx.strokeStyle = color;
        ctx.lineWidth = 1;

        // Draw Pill
        let tagX = x + 8;
        let tagY = y - 18;

        if (driver.grid_mode) {
            const side = driver.grid_side || 1;
            tagX = side < 0 ? x - boxWidth - 14 : x + 10;
            tagY = y - 12;
        } else if (!driver.compact_label) {
            const placed = this._placeLabel(tagX, tagY, boxWidth, boxHeight);
            tagX = placed.x;
            tagY = placed.y;
        }

        if (driver.compact_label && !driver.grid_mode) {
            const compactW = textWidth + 8;
            const compactH = 12;
            const cx = x - compactW / 2;
            const cy = y - 20;
            ctx.beginPath();
            ctx.roundRect(cx, cy, compactW, compactH, 3);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = '#ffffff';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(driver.driver, x, cy + compactH / 2 + 0.5);
        } else {
            ctx.beginPath();
            ctx.roundRect(tagX, tagY, boxWidth, boxHeight, 3);
            ctx.fill();
            ctx.stroke();

            // Name Text
            ctx.fillStyle = '#ffffff';
            ctx.textAlign = 'left';
            ctx.textBaseline = 'middle';
            ctx.fillText(driver.driver, tagX + 6, tagY + 7);

            // 3. Tire Compound Indicator (Circle with Letter)
            if (driver.compound) {
                this._drawTireIndicator(ctx, x + 8 + boxWidth + 2, tagY + 7, driver.compound);
            }
        }

        // 4. Pit Status
        if (driver.in_pit) {
            this._drawPitBadge(ctx, x, y + 20);
        }

        ctx.restore();
    }

    _drawTireIndicator(ctx, x, y, compound) {
        const tireColors = {
            'SOFT': '#ff3333',
            'MEDIUM': '#ffd700',
            'HARD': '#f0f0f0',
            'INTERMEDIATE': '#39b54a',
            'WET': '#0067ad'
        };
        const letter = compound.charAt(0).toUpperCase();
        const color = tireColors[compound.toUpperCase()] || '#888';

        ctx.beginPath();
        ctx.arc(x + 5, y, 6, 0, Math.PI * 2);
        ctx.fillStyle = '#111';
        ctx.fill();

        ctx.strokeStyle = color;
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = color;
        ctx.font = "bold 8px 'Titillium Web', sans-serif";
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(letter, x + 5, y + 1);
    }

    _drawPitBadge(ctx, x, y) {
        ctx.fillStyle = '#ffd100';
        ctx.beginPath();
        ctx.roundRect(x - 10, y, 20, 10, 2);
        ctx.fill();

        ctx.fillStyle = '#000';
        ctx.font = "bold 8px 'Titillium Web', sans-serif";
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('PIT', x, y + 5);
    }

    _worldToScreen(driver, transform) {
        if (driver && driver.screen) {
            return [driver.x, driver.y];
        }
        if (!transform) return [0, 0];
        const { minX, maxY, scale, offsetX, offsetY } = transform;
        return [
            offsetX + (driver.x - minX) * scale,
            offsetY + (maxY - driver.y) * scale
        ];
    }

    getDriverScreenPosition(driver, transform) {
        return this._worldToScreen(driver, transform);
    }

    _hexToRgba(hex, alpha) {
        const r = parseInt(hex.slice(1, 3), 16);
        const g = parseInt(hex.slice(3, 5), 16);
        const b = parseInt(hex.slice(5, 7), 16);
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
    }

    _placeLabel(x, y, w, h) {
        const rect = { x, y, w, h };
        let attempts = 0;
        while (this._rectOverlaps(rect, this.labelRects) && attempts < 10) {
            rect.y += h + 4;
            attempts += 1;
        }
        this.labelRects.push(rect);
        return rect;
    }

    _rectOverlaps(rect, others) {
        for (const o of others) {
            const overlapX = rect.x < o.x + o.w + 2 && rect.x + rect.w + 2 > o.x;
            const overlapY = rect.y < o.y + o.h + 2 && rect.y + rect.h + 2 > o.y;
            if (overlapX && overlapY) return true;
        }
        return false;
    }
}
