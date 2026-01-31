/**
 * Race Engine - Frame management and playback
 * Enhanced with interpolation and bidirectional seeking
 */

import { fetchRaceFrames } from './api.js';

export class RaceEngine {
  constructor(event, fps = 30) {
    this.event = event;
    this.fps = fps;
    this.frames = [];
    this.cursor = 0;
    this.playing = false;
    this.chunkSize = 300;
    this.nextFetch = 0;
    this.totalFrames = 0;
    this.meta = null;
  }

  setMeta(meta) {
    this.meta = meta;
    this.totalFrames = meta.total_frames || 0;
  }

  async prime() {
    this.frames = [];
    this.cursor = 0;
    this.nextFetch = 0;
    await this.loadMore();
  }

  async loadMore() {
    if (!this.event) return;

    try {
      const data = await fetchRaceFrames(this.event, this.nextFetch, this.chunkSize);
      if (data.frames && data.frames.length) {
        this.frames.push(...data.frames);
        this.nextFetch += data.frames.length;
      }
    } catch (err) {
      console.error('Failed to load frames:', err);
    }
  }

  currentFrame() {
    return this.frames[this.cursor] || null;
  }

  previousFrame() {
    return this.frames[Math.max(0, this.cursor - 1)] || null;
  }

  async step(steps = 1) {
    // Load more frames if needed
    if (this.cursor >= this.frames.length - 50) {
      await this.loadMore();
    }

    this.cursor = Math.min(this.cursor + steps, this.frames.length - 1);
    return this.currentFrame();
  }

  stepBack(steps = 1) {
    this.cursor = Math.max(0, this.cursor - steps);
    return this.currentFrame();
  }

  setTimeIndex(idx) {
    this.cursor = Math.max(0, Math.min(idx, this.frames.length - 1));
    return this.currentFrame();
  }

  /**
   * Seek by time (seconds)
   */
  async seekByTime(deltaSeconds) {
    const currentFrame = this.currentFrame();
    if (!currentFrame) return null;

    const targetTime = currentFrame.t + deltaSeconds;

    // Find closest frame
    let bestIdx = this.cursor;
    let bestDiff = Infinity;

    for (let i = 0; i < this.frames.length; i++) {
      const diff = Math.abs(this.frames[i].t - targetTime);
      if (diff < bestDiff) {
        bestDiff = diff;
        bestIdx = i;
      }
    }

    // If seeking forward and we might need more frames
    if (deltaSeconds > 0 && bestIdx >= this.frames.length - 10) {
      await this.loadMore();
      // Retry search
      for (let i = bestIdx; i < this.frames.length; i++) {
        const diff = Math.abs(this.frames[i].t - targetTime);
        if (diff < bestDiff) {
          bestDiff = diff;
          bestIdx = i;
        }
      }
    }

    this.cursor = bestIdx;
    return this.currentFrame();
  }

  /**
   * Get interpolated position between frames (for smooth rendering)
   */
  getInterpolatedFrame(subFrame = 0) {
    const current = this.frames[this.cursor];
    const next = this.frames[this.cursor + 1];

    if (!current) return null;
    if (!next || subFrame === 0) return current;

    // Interpolate driver positions
    const t = Math.min(1, Math.max(0, subFrame));
    const interpolated = {
      ...current,
      drivers: current.drivers.map(d => {
        const nextD = next.drivers.find(nd => nd.driver === d.driver);
        if (!nextD) return d;

        return {
          ...d,
          x: d.x + (nextD.x - d.x) * t,
          y: d.y + (nextD.y - d.y) * t,
          s: d.s + (nextD.s - d.s) * t
        };
      })
    };

    return interpolated;
  }

  getTotalTime() {
    if (this.frames.length === 0) return 0;
    return this.frames[this.frames.length - 1].t;
  }

  getCurrentTime() {
    const frame = this.currentFrame();
    return frame ? frame.t : 0;
  }

  getProgress() {
    if (this.frames.length === 0) return 0;
    return this.cursor / (this.frames.length - 1);
  }
}
