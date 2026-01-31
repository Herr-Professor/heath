/**
 * Track Renderer - F1-style track visualization
 * Handles: track surface, sectors, DRS zones, pit lane, start/finish
 */

export class TrackRenderer {
    constructor(canvas) {
        this.canvas = canvas;
        this.ctx = canvas.getContext('2d');
        this.track = null;
        this.transform = null;
        this.camera = { x: 0, y: 0, zoom: 1 };
        this.followDriver = null;

        // Visual settings
        this.settings = {
            trackWidth: 12,
            trackColor: '#2a3441',
            trackBorder: '#4a5568',
            trackGlow: 'rgba(255, 255, 255, 0.05)',
            sectorColors: ['#ff6b6b', '#ffd93d', '#6bcb77'],
            drsColor: '#00d4ff',
            pitLaneColor: '#6b7280',
            startFinishWidth: 6
        };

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

    setCamera(camera) {
        this.camera = { ...this.camera, ...camera };
        this._computeTransform();
    }

    resetCamera() {
        this.camera = { x: 0, y: 0, zoom: 1 };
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
        const pad = 40;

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

        // Clear canvas with gradient background
        const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h));
        bgGrad.addColorStop(0, '#0d1117');
        bgGrad.addColorStop(1, '#010409');
        ctx.fillStyle = bgGrad;
        ctx.fillRect(0, 0, w, h);

        // Draw components
        this._drawTrackSurface(ctx, raceState);
        this._drawDRSZones(ctx);
        this._drawSectors(ctx);
        this._drawStartFinish(ctx);

        return this.transform;
    }

    _drawTrackSurface(ctx, raceState) {
        const pts = this.track.ref_points;
        if (!pts || pts.length < 2) return;

        ctx.save();
        ctx.lineJoin = 'round';
        ctx.lineCap = 'round';

        // Outer glow when SC/VSC
        if (raceState === 'SC' || raceState === 'VSC') {
            ctx.strokeStyle = raceState === 'SC' ? 'rgba(255, 209, 0, 0.3)' : 'rgba(153, 69, 255, 0.3)';
            ctx.lineWidth = this.settings.trackWidth + 16;
            ctx.setLineDash([]);
            this._strokeTrack(ctx, pts);
        }

        // Track background (dark)
        ctx.strokeStyle = this.settings.trackColor;
        ctx.lineWidth = this.settings.trackWidth + 4;
        ctx.setLineDash([]);
        this._strokeTrack(ctx, pts);

        // Track surface with subtle gradient effect
        const grad = ctx.createLinearGradient(0, 0, this.transform.width, this.transform.height);
        grad.addColorStop(0, '#3a4553');
        grad.addColorStop(0.5, '#4a5568');
        grad.addColorStop(1, '#3a4553');
        ctx.strokeStyle = grad;
        ctx.lineWidth = this.settings.trackWidth;
        this._strokeTrack(ctx, pts);

        // Track edge lines (white dashes)
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.3)';
        ctx.lineWidth = 1;
        ctx.setLineDash([8, 8]);
        this._strokeTrackOffset(ctx, pts, this.settings.trackWidth / 2 + 1);
        this._strokeTrackOffset(ctx, pts, -(this.settings.trackWidth / 2 + 1));
        ctx.setLineDash([]);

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
        ctx.lineWidth = this.settings.trackWidth + 2;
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

            // Glow effect
            ctx.strokeStyle = 'rgba(0, 212, 255, 0.3)';
            ctx.lineWidth = this.settings.trackWidth + 10;
            ctx.beginPath();
            zonePts.forEach((p, i) => {
                const [x, y] = this.worldToScreen(p);
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            // DRS zone line
            ctx.strokeStyle = this.settings.drsColor;
            ctx.lineWidth = 3;
            ctx.beginPath();
            zonePts.forEach((p, i) => {
                const [x, y] = this.worldToScreen(p);
                if (i === 0) ctx.moveTo(x, y);
                else ctx.lineTo(x, y);
            });
            ctx.stroke();

            // DRS label
            if (zonePts.length > 0) {
                const midPt = zonePts[Math.floor(zonePts.length / 2)];
                const [x, y] = this.worldToScreen(midPt);
                ctx.fillStyle = this.settings.drsColor;
                ctx.font = 'bold 10px Rajdhani, sans-serif';
                ctx.textAlign = 'center';
                ctx.fillText('DRS', x, y - 12);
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
        ctx.font = 'bold 11px Teko, sans-serif';
        ctx.textAlign = 'center';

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

            // Sector marker line
            ctx.strokeStyle = this.settings.sectorColors[idx];
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(x, y, 8, 0, Math.PI * 2);
            ctx.stroke();

            // Sector label
            ctx.fillStyle = this.settings.sectorColors[idx];
            ctx.fillText(sectorLabels[idx + 1], x, y - 14);
        });

        // S1 label at start
        if (pts.length > 0) {
            const [x, y] = this.worldToScreen(pts[0]);
            ctx.fillStyle = this.settings.sectorColors[0];
            ctx.fillText('S1', x + 16, y);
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

    getTransform() {
        return this.transform;
    }
}
