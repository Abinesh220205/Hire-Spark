/** Pure geometry helpers for gaze / head-pose estimation from MediaPipe Face Mesh landmarks (478 points with iris). */
export interface Pt { x: number; y: number; z?: number }

export interface Pose { irisX: number; yaw: number; pitch: number }

const mid = (a: Pt, b: Pt): Pt => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

export function poseFromLandmarks(lm: Pt[]): Pose | null {
  if (lm.length < 474) return null; // iris landmarks missing (refineLandmarks off)
  const ratio = (v: number, a: number, b: number) => (b === a ? 0.5 : (v - a) / (b - a));
  const irisX = (ratio(lm[468].x, lm[33].x, lm[133].x) + ratio(lm[473].x, lm[362].x, lm[263].x)) / 2; // 0.5 = looking straight
  const yaw = ratio(lm[1].x, lm[234].x, lm[454].x); // nose position between the cheeks; 0.5 = facing camera
  const eyes = mid(lm[33], lm[263]);
  const pitch = ratio(lm[1].y, eyes.y, lm[152].y); // nose between eye-line and chin; ~0.42 facing camera
  return { irisX, yaw, pitch };
}

export const LIMITS = { iris: 0.16, yaw: 0.2, pitchLow: 0.26, pitchHigh: 0.6 };

/** True when the candidate is clearly looking away from the screen (eyes sideways, head turned, or head down/up). */
export function lookingAway(p: Pose): boolean {
  return Math.abs(p.irisX - 0.5) > LIMITS.iris || Math.abs(p.yaw - 0.5) > LIMITS.yaw || p.pitch > LIMITS.pitchHigh || p.pitch < LIMITS.pitchLow;
}

/** Voice vs. other noise: speech energy sits mostly in 300-3400 Hz. `bins` = analyser byte-frequency data. */
export function speechShare(bins: Uint8Array, sampleRate: number): number {
  const hz = sampleRate / 2 / bins.length;
  let band = 0, all = 0;
  for (let i = 1; i < bins.length; i++) { const e = (bins[i] / 255) ** 2, f = i * hz; all += e; if (f >= 300 && f <= 3400) band += e; }
  return all === 0 ? 0 : band / all;
}
