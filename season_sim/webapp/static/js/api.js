export async function fetchEvents() {
  const res = await fetch('/api/events');
  return res.json();
}

export async function fetchRaceMeta(event) {
  const res = await fetch(`/api/race_detailed?event=${encodeURIComponent(event)}`);
  return res.json();
}

export async function fetchRaceFrames(event, start, count) {
  const res = await fetch(`/api/race_frames?event=${encodeURIComponent(event)}&start=${start}&count=${count}`);
  return res.json();
}

export async function fetchTrack(event) {
  const res = await fetch(`/api/track?event=${encodeURIComponent(event)}`);
  return res.json();
}
