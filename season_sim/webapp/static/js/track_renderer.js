/**
 * Track Renderer - Premium F1 Broadcast Quality Visualization
 * Handles: track surface, sectors, DRS zones, pit lane, start/finish, kerbs
 */

export class TrackRenderer {
    constructor(canvas) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.track = null;
        this.transform = null;
        this.followDriver = null;
        this.animationFrame = 0;
        this.gridOverlay = null;

        // Premium F1 Broadcast Visual Settings
        this.settings = {
            // Track dimensions - refined for clarity
            trackWidthPx: 28,
            borderWidthPx: 2,

            // Track surface colors - realistic asphalt
            trackColor: '#1a1d21',
            trackHighlight: '#252830',
            trackShadow: '#0d0f12',

            // Track markings
            borderColor: 'rgba(255, 255, 255, 0.9)',
            centerLineColor: 'rgba(255, 255, 255, 0.15)',
            kerbColors: { red: '#e10600', white: '#ffffff' },

            // Sector colors - F1 style
            sectorColors: ['#ff5555', '#ffd100', '#00d4ff'],
            sectorGlow: 0.4,

            // DRS visualization
            drsColor: '#00d4ff',
            drsGlowIntensity: 0.6,
            drsPulseSpeed: 0.02,

            // Pit lane
            pitLaneColor: '#3a3f4a',
            pitLaneWidth: 4,

            // Start/finish
            startFinishWidth: 6,
            checkeredSize: 5,

            // Corner labels
            cornerBgColor: 'rgba(30, 33, 40, 0.95)',
            cornerBorderColor: 'rgba(255, 255, 255, 0.3)',
            cornerTextColor: '#ffffff',

            // Overall polish
            antiAlias: true,
            shadowBlur: 12,
            glowEnabled: true,

            // Layout
            trackPadding: 24,
            defaultZoom: 1.0
        };

        this.camera = { x: 0, y: 0, zoom: this.settings.defaultZoom };

        // DRS pulse state
        this.drsPulse = 0;

        // Setup canvas resize handler
        this._setupResize();
    }

    _setupResize() {
        const resize = () => {
            const rect = this.canvas.parentElement.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            this.canvas.width = rect.width * dpr;
            this.canvas.height = rect.height * dpr;
            this.ctx.scale(dpr, dpr);
            this.canvas.style.width = `${rect.width}px`;
            this.canvas.style.height = `${rect.height}px`;
        };

        resize();
        window.addEventListener('resize', resize);
    }

    setTrack(track) {
        this.track = track;
        this._computeTransform();
    }

    setGridOverlay(slots) {
        this.gridOverlay = Array.isArray(slots) ? slots : null;
    }

    clearGridOverlay() {
        this.gridOverlay = null;
    }

    setCamera(camera) {
        this.camera = { ...this.camera, ...camera };
        this._computeTransform();
    }

    resetCamera() {
        this.camera = { x: 0, y: 0, zoom: this.settings.defaultZoom };
        this.followDriver = null;
        this._computeTransform();
    }

    _computeTransform() {
        if (!this.track || !this.track.ref_points) return;

        const pts = this.track.ref_points;
        const xs = pts.map(p => p[0]);
        const ys = pts.map(p => p[1]);
        const minX = Math.min(...xs), maxX = Math.max(...xs);
        const minY = Math.min(...ys), maxY = Math.max(...ys);

        const dpr = window.devicePixelRatio || 1;
        const w = this.canvas.width / dpr;
        const h = this.canvas.height / dpr;
        const pad = this.settings.trackPadding;

        const availW = w - pad * 2;
        const availH = h - pad * 2;
        const baseScale = Math.min(availW / (maxX - minX || 1), availH / (maxY - minY || 1));
        const scale = baseScale * this.camera.zoom;

        const trackScreenW = (maxX - minX) * scale;
        const trackScreenH = (maxY - minY) * scale;
        const offsetX = (w - trackScreenW) / 2 + this.camera.x;
        const offsetY = (h - trackScreenH) / 2 + this.camera.y;

        this.transform = {
            minX, maxX, minY, maxY,
            scale, offsetX, offsetY,
            width: w, height: h
        };
    }

    worldToScreen(point) {
        if (!this.transform) return [0, 0];
        const { minX, maxY, scale, offsetX, offsetY } = this.transform;
        return [
            offsetX + (point[0] - minX) * scale,
            offsetY + (maxY - point[1]) * scale
        ];
    }

    render(raceState = 'GREEN') {
        if (!this.track || !this.transform) return this.transform;

        const ctx = this.ctx;
        const dpr = window.devicePixelRatio || 1;
        const w = this.canvas.width / dpr;
        const h = this.canvas.height / dpr;

        // Update animation state
        this.animationFrame++;
        this.drsPulse = Math.sin(this.animationFrame * this.settings.drsPulseSpeed) * 0.5 + 0.5;

        // Premium background gradient
        const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.8);
        bgGrad.addColorStop(0, '#0f1216');
        bgGrad.addColorStop(0.5, '#0a0c10');
        bgGrad.addColorStop(1, '#050607');
        ctx.fillStyle = bgGrad;
        ctx.fillRect(0, 0, w, h);

        // Subtle grid pattern for depth
        this._drawBackgroundGrid(ctx, w, h);

        // Draw components in order (back to front)
        this._drawTrackShadow(ctx);
        this._drawTrackSurface(ctx, raceState);
        this._drawKerbs(ctx);
        this._drawDRSZones(ctx);
        this._drawSectors(ctx);
        this._drawCorners(ctx);
        this._drawStartFinish(ctx);
        this._drawGridBoxes(ctx);

        // Race state overlay
        if (raceState === 'SC' || raceState === 'VSC') {
            this._drawRaceStateOverlay(ctx, w, h, raceState);
        }

        return this.transform;
    }

    renderGridScene(rows = 10) {
        const ctx = this.ctx;
        const dpr = window.devicePixelRatio || 1;
        const w = this.canvas.width / dpr;
        const h = this.canvas.height / dpr;

        // Background
        const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.8);
        bgGrad.addColorStop(0, '#0f1216');
        bgGrad.addColorStop(0.5, '#0a0c10');
        bgGrad.addColorStop(1, '#050607');
        ctx.fillStyle = bgGrad;
        ctx.fillRect(0, 0, w, h);
        this._drawBackgroundGrid(ctx, w, h);

        const roadWidth = Math.min(w * 0.88, w - 80);
        const roadHeight = Math.min(180, h * 0.25);
        const roadX = (w - roadWidth) / 2;
        const roadY = (h - roadHeight) / 2;

        // Road base
        ctx.save();
        ctx.fillStyle = this.settings.trackColor;
        ctx.fillRect(roadX, roadY, roadWidth, roadHeight);

        // Road edges
        ctx.strokeStyle = this.settings.borderColor;
        ctx.lineWidth = 3;
        ctx.strokeRect(roadX, roadY, roadWidth, roadHeight);

        // Kerbs (top/bottom)
        ctx.fillStyle = this.settings.kerbColors.red;
        ctx.fillRect(roadX, roadY - 6, roadWidth, 6);
        ctx.fillRect(roadX, roadY + roadHeight, roadWidth, 6);
        ctx.fillStyle = this.settings.kerbColors.white;
        for (let i = 0; i < roadWidth; i += 24) {
            ctx.fillRect(roadX + i, roadY - 6, 12, 6);
            ctx.fillRect(roadX + i, roadY + roadHeight, 12, 6);
        }

        // Center line
        ctx.strokeStyle = this.settings.centerLineColor;
        ctx.lineWidth = 1;
        ctx.setLineDash([18, 22]);
        ctx.beginPath();
        ctx.moveTo(roadX, roadY + roadHeight / 2);
        ctx.lineTo(roadX + roadWidth, roadY + roadHeight / 2);
        ctx.stroke();
        ctx.setLineDash([]);

        // Grid boxes
        const rowsSafe = Math.max(1, rows);
        const usable = roadWidth * 0.8;
        const startX = roadX + roadWidth * 0.1;
        const rowSpacing = rowsSafe > 1 ? usable / (rowsSafe - 1) : 0;
        const boxW = Math.min(38, rowSpacing * 0.7);
        const boxH = Math.min(18, roadHeight * 0.25);
        const topY = roadY + roadHeight * 0.30;
        const botY = roadY + roadHeight * 0.62;
        ctx.strokeStyle = 'rgba(255,255,255,0.35)';
        ctx.lineWidth = 1;
        for (let r = 0; r < rowsSafe; r++) {
            const x = startX + r * rowSpacing - boxW / 2;
            ctx.strokeRect(x, topY - boxH / 2, boxW, boxH);
            ctx.strokeRect(x, botY - boxH / 2, boxW, boxH);
        }

        ctx.restore();

        return {
            transform: { screen: true },
            roadX,
            roadY,
            roadWidth,
            roadHeight,
            startX,
            rowSpacing,
            topY,
            botY
        };
    }

    _drawBackgroundGrid(ctx, w, h) {
        ctx.save();
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.02)';
        ctx.lineWidth = 1;

        const gridSize = 40;
        ctx.beginPath();
        for (let x = 0; x < w; x += gridSize) {
            ctx.moveTo(x, 0);
            ctx.lineTo(x, h);
        }
        for (let y = 0; y < h; y += gridSize) {
            ctx.moveTo(0, y);
            ctx.lineTo(w, y);
        }
        ctx.stroke();
        ctx.restore();
    }

    _drawTrackShadow(ctx) {
        const pts = this.track.ref_points;
        if (!pts || pts.length < 2) return;

        ctx.save();
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';

        // Outer shadow for depth
        ctx.strokeStyle = 'rgba(0, 0, 0, 0.4)';
        ctx.lineWidth = this.settings.trackWidthPx + 16;
        ctx.filter = 'blur(8px)';
        this._strokeTrack(ctx, pts);
        ctx.filter = 'none';

        ctx.restore();
    }

    _drawTrackSurface(ctx, raceState) {
        const pts = this.track.ref_points;
        if (!pts || pts.length < 2) return;

        ctx.save();
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';

        // SC/VSC glow effect
        if (raceState === 'SC' || raceState === 'VSC') {
            const glowColor = raceState === 'SC'
                ? 'rgba(255, 209, 0, 0.15)'
                : 'rgba(153, 69, 255, 0.15)';
            ctx.strokeStyle = glowColor;
            ctx.lineWidth = this.settings.trackWidthPx + 20;
            this._strokeTrack(ctx, pts);
        }

        // Track border (white edge lines)
        ctx.strokeStyle = this.settings.borderColor;
        ctx.lineWidth = this.settings.trackWidthPx + this.settings.borderWidthPx * 2;
        this._strokeTrack(ctx, pts);

        // Track surface with gradient effect
        const surfaceGrad = ctx.createLinearGradient(0, 0, this.transform.width, this.transform.height);
        surfaceGrad.addColorStop(0, this.settings.trackColor);
        surfaceGrad.addColorStop(0.5, this.settings.trackHighlight);
        surfaceGrad.addColorStop(1, this.settings.trackColor);

        ctx.strokeStyle = surfaceGrad;
        ctx.lineWidth = this.settings.trackWidthPx;
        this._strokeTrack(ctx, pts);

        // Subtle centerline
        ctx.strokeStyle = this.settings.centerLineColor;
        ctx.lineWidth = 1;
        ctx.setLineDash([15, 25]);
        this._strokeTrack(ctx, pts);
        ctx.setLineDash([]);

        ctx.restore();
    }

    _drawKerbs(ctx) {
        // Draw kerbs at corners - red/white stripes
        const corners = this.track.corners || [];
        if (corners.length === 0) return;

        ctx.save();
        // Kerb drawing would go here - simplified for now
        ctx.restore();
    }

    _drawRaceStateOverlay(ctx, w, h, state) {
        ctx.save();
        const overlayColor = state === 'SC'
            ? 'rgba(255, 209, 0, 0.03)'
            : 'rgba(153, 69, 255, 0.03)';
        ctx.fillStyle = overlayColor;
        ctx.fillRect(0, 0, w, h);
        ctx.restore();
    }

    _strokeTrack(ctx, pts) {
        ctx.beginPath();
        pts.forEach((p, i) => {
            const [x, y] = this.worldToScreen(p);
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        });
        ctx.stroke();
    }

    _strokeTrackOffset(ctx, pts, offset) {
        ctx.beginPath();
        for (let i = 0; i < pts.length; i++) {
            const p0 = pts[i === 0 ? pts.length - 2 : i - 1];
            const p1 = pts[i];
            const p2 = pts[i === pts.length - 1 ? 1 : i + 1];

            const tx = p2[0] - p0[0];
            const ty = p2[1] - p0[1];
            const len = Math.hypot(tx, ty) || 1;
            const nx = -ty / len;
            const ny = tx / len;

            const shifted = [p1[0] + nx * offset / this.transform.scale, p1[1] + ny * offset / this.transform.scale];
            const [x, y] = this.worldToScreen(shifted);

            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
        }
        ctx.stroke();
    }

    _drawDRSZones(ctx) {
        const s = this.track.s || [];
        const pts = this.track.ref_points;
        if (!s.length || !pts.length) return;

        const drsZones = this.track.drs_zones || [];
        const totalLen = this.track.total_length || s[s.length - 1];

        // Fallback DRS zones if not defined
        const zones = drsZones.length ? drsZones : [
            { start_s: totalLen * 0.18, end_s: totalLen * 0.25 },
            { start_s: totalLen * 0.55, end_s: totalLen * 0.62 }
        ];

        ctx.save();
        ctx.lineWidth = this.settings.trackWidthPx + 2;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';

        zones.forEach(zone => {
            // Find points in zone
            const zonePts = [];
            for (let i = 0; i < s.length; i++) {
                if (s[i] >= zone.start_s && s[i] <= zone.end_s) {
                    zonePts.push(pts[i]);
                }
            }

            if (zonePts.length < 2) return;

            // Animated pulsing outer glow
            const pulseIntensity = 0.2 + this.drsPulse * 0.3; // 0.2 to 0.5
            ctx.strokeStyle = `rgba(0, 212, 255, ${pulseIntensity})`;
            ctx.lineWidth = this.settings.trackWidthPx + 14 + this.drsPulse * 6;
            ctx.beginPath();
            zonePts.forEach((p, i) => {
                const [x, y] = this.worldToScreen(p);
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            // Inner glow
            ctx.strokeStyle = 'rgba(0, 212, 255, 0.4)';
            ctx.lineWidth = this.settings.trackWidthPx + 6;
            ctx.beginPath();
            zonePts.forEach((p, i) => {
                const [x, y] = this.worldToScreen(p);
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            // DRS zone core line
            ctx.strokeStyle = this.settings.drsColor;
            ctx.lineWidth = 3;
            ctx.beginPath();
            zonePts.forEach((p, i) => {
                const [x, y] = this.worldToScreen(p);
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            // DRS label with background pill
            if (zonePts.length > 0) {
                const midPt = zonePts[Math.floor(zonePts.length / 2)];
                const [x, y] = this.worldToScreen(midPt);

                // Label background
                ctx.fillStyle = 'rgba(0, 20, 30, 0.85)';
                ctx.beginPath();
                ctx.roundRect(x - 16, y - 24, 32, 16, 4);
                ctx.fill();
                ctx.strokeStyle = this.settings.drsColor;
                ctx.lineWidth = 1;
                ctx.stroke();

                // Label text
                ctx.fillStyle = this.settings.drsColor;
                ctx.font = "bold 10px 'Titillium Web', sans-serif";
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                ctx.fillText('DRS', x, y - 16);
            }
        });

        ctx.restore();
    }

    _drawSectors(ctx) {
        const s = this.track.s || [];
        const pts = this.track.ref_points;
        if (!s.length || !pts.length) return;

        const totalLen = this.track.total_length || s[s.length - 1];
        const sector1End = this.track.sector1_end || totalLen * 0.33;
        const sector2End = this.track.sector2_end || totalLen * 0.66;

        const sectorBoundaries = [sector1End, sector2End];
        const sectorLabels = ['S1', 'S2', 'S3'];

        ctx.save();

        // Draw sector boundary markers
        sectorBoundaries.forEach((boundary, idx) => {
            let closestIdx = 0;
            let minDist = Infinity;
            for (let i = 0; i < s.length; i++) {
                const d = Math.abs(s[i] - boundary);
                if (d < minDist) { minDist = d; closestIdx = i; }
            }

            const p = pts[closestIdx];
            const [x, y] = this.worldToScreen(p);
            const color = this.settings.sectorColors[idx];

            // Sector marker glow
            ctx.shadowColor = color;
            ctx.shadowBlur = 8;

            // Sector marker circle
            ctx.fillStyle = 'rgba(20, 22, 28, 0.9)';
            ctx.strokeStyle = color;
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(x, y, 10, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();

            // Sector label
            ctx.shadowBlur = 0;
            ctx.fillStyle = color;
            ctx.font = "bold 11px 'Titillium Web', sans-serif";
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(sectorLabels[idx + 1], x, y);
        });

        // S1 label at start
        if (pts.length > 0) {
            const [x, y] = this.worldToScreen(pts[0]);
            const color = this.settings.sectorColors[0];

            ctx.shadowColor = color;
            ctx.shadowBlur = 8;
            ctx.fillStyle = 'rgba(20, 22, 28, 0.9)';
            ctx.strokeStyle = color;
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(x + 18, y, 10, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();

            ctx.shadowBlur = 0;
            ctx.fillStyle = color;
            ctx.font = "bold 11px 'Titillium Web', sans-serif";
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText('S1', x + 18, y);
        }

        ctx.restore();
    }

    _drawStartFinish(ctx) {
        const s = this.track.s || [];
        const pts = this.track.ref_points;
        if (!s.length || !pts.length) return;

        // Find start/finish position
        let idx = 0;
        if (this.track.start_s != null) {
            let best = Infinity;
            for (let i = 0; i < s.length; i++) {
                const d = Math.abs(s[i] - this.track.start_s);
                if (d < best) { best = d; idx = i; }
            }
        }

        const p1 = pts[idx];
        const p2 = pts[Math.min(pts.length - 1, idx + 2)];

        // Calculate perpendicular direction
        const tx = p2[0] - p1[0];
        const ty = p2[1] - p1[1];
        const len = Math.hypot(tx, ty) || 1;
        const nx = -ty / len;
        const ny = tx / len;

        const width = 24 / this.transform.scale;
        const a = [p1[0] - nx * width, p1[1] - ny * width];
        const b = [p1[0] + nx * width, p1[1] + ny * width];

        const [x1, y1] = this.worldToScreen(a);
        const [x2, y2] = this.worldToScreen(b);

        ctx.save();

        // Draw checkered pattern
        const segments = 8;
        for (let i = 0; i < segments; i++) {
            const t1 = i / segments;
            const t2 = (i + 1) / segments;
            const xa = x1 + (x2 - x1) * t1;
            const ya = y1 + (y2 - y1) * t1;
            const xb = x1 + (x2 - x1) * t2;
            const yb = y1 + (y2 - y1) * t2;

            ctx.strokeStyle = i % 2 === 0 ? '#ffffff' : '#000000';
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.moveTo(xa, ya);
            ctx.lineTo(xb, yb);
            ctx.stroke();
        }

        // Label
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 10px Rajdhani, sans-serif';
        ctx.textAlign = 'left';
        ctx.fillText('START/FINISH', x1 + 8, y1 - 8);

        ctx.restore();
    }

    _drawGridBoxes(ctx) {
        if (!this.gridOverlay || !this.gridOverlay.length) return;

        ctx.save();
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.45)';
        ctx.lineWidth = 1;

        this.gridOverlay.forEach(slot => {
            const [sx, sy] = this.worldToScreen([slot.x, slot.y]);
            const w = (slot.widthPx || 24);
            const h = (slot.heightPx || 14);
            const angle = slot.angle || 0;

            ctx.save();
            ctx.translate(sx, sy);
            ctx.rotate(angle);
            ctx.strokeRect(-w / 2, -h / 2, w, h);
            ctx.restore();
        });

        ctx.restore();
    }

    _drawCorners(ctx) {
        if (!this.track.corners || this.track.corners.length === 0) return;

        ctx.save();

        this.track.corners.forEach(corner => {
            const [cx, cy] = this.worldToScreen([corner.x, corner.y]);

            // Draw corner number circle
            ctx.fillStyle = 'rgba(100, 100, 100, 0.8)';
            ctx.beginPath();
            ctx.arc(cx, cy, 12, 0, Math.PI * 2);
            ctx.fill();

            // Draw corner number text
            ctx.fillStyle = '#ffffff';
            ctx.font = 'bold 9px Rajdhani, sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            const cornerLabel = `${corner.number}${corner.letter || ''}`;
            ctx.fillText(cornerLabel, cx, cy);

            // Draw line from corner to track
            ctx.strokeStyle = 'rgba(100, 100, 100, 0.5)';
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            // Find closest track point
            const pts = this.track.ref_points;
            let closestPt = pts[0];
            let minDist = Infinity;
            for (const pt of pts) {
                const dx = pt[0] - corner.x;
                const dy = pt[1] - corner.y;
                const dist = Math.sqrt(dx * dx + dy * dy);
                if (dist < minDist) {
                    minDist = dist;
                    closestPt = pt;
                }
            }
            const [tx, ty] = this.worldToScreen(closestPt);
            ctx.lineTo(tx, ty);
            ctx.stroke();
        });

        ctx.restore();
    }

    getTransform() {
        return this.transform;
    }
}
