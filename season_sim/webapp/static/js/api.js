async function requestJson(url) {
  const res = await fetch(url);
  const payload = await res.json();
  if (!res.ok) {
    throw new Error(payload?.error || `Request failed: ${res.status}`);
  }
  return payload;
}

export async function fetchEvents() {
  return requestJson('/api/events');
}

export async function fetchRaceMeta(event) {
  return requestJson(`/api/race_detailed?event=${encodeURIComponent(event)}`);
}

export async function fetchRaceFrames(event, start, count) {
  return requestJson(`/api/race_frames?event=${encodeURIComponent(event)}&start=${start}&count=${count}`);
}

export async function fetchTrack(event) {
  return requestJson(`/api/track?event=${encodeURIComponent(event)}`);
}
