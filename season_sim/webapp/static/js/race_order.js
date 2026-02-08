/**
 * Race order helpers
 * Keeps ranking logic consistent across leaderboard, telemetry, and camera follow.
 */

function finiteNumber(value, fallback = 0) {
    return Number.isFinite(value) ? value : fallback;
}

function resolveTrackLength(frame, fallback = 5000) {
    if (!frame) return fallback;
    const len = finiteNumber(frame.track_length, finiteNumber(frame.track_length_m, fallback));
    return len > 0 ? len : fallback;
}

function driverProgress(driver, trackLength) {
    if (Number.isFinite(driver.total_distance)) {
        return driver.total_distance;
    }

    const lap = finiteNumber(driver.lap, 1);
    const s = finiteNumber(driver.s, 0);
    return (lap - 1) * trackLength + s;
}

export function rankDriversByProgress(frame) {
    if (!frame || !Array.isArray(frame.drivers) || frame.drivers.length === 0) return [];

    const trackLength = resolveTrackLength(frame);
    const ranked = frame.drivers.map((driver, idx) => ({
        driver,
        idx,
        progress: driverProgress(driver, trackLength),
        stateRank: driver.out_of_race ? 2 : (driver.in_pit ? 1 : 0)
    }));

    ranked.sort((a, b) => {
        if (a.stateRank !== b.stateRank) return a.stateRank - b.stateRank;
        if (b.progress !== a.progress) return b.progress - a.progress;

        const aPos = Number.isFinite(a.driver.position) ? a.driver.position : Infinity;
        const bPos = Number.isFinite(b.driver.position) ? b.driver.position : Infinity;
        if (aPos !== bPos) return aPos - bPos;

        return a.idx - b.idx;
    });

    return ranked.map((entry, index) => ({
        ...entry.driver,
        position: index + 1,
        race_progress: entry.progress
    }));
}

export function findLeaderDriverId(frame) {
    const ranked = rankDriversByProgress(frame);
    return ranked.length ? ranked[0].driver : null;
}
