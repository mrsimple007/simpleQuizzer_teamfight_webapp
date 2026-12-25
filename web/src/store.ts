// Hand-off between screens that is not worth a URL: the result of the test just finished.
import type { AttResult } from "./api";
export type Cell = "ok" | "bad" | "skip";
export type LastResult = {
  mode: "quiz" | "review";
  quizId?: string;
  title: string;
  correct: number;
  wrong: number;
  skipped: number;
  total: number;
  seconds: number;
  cells: Cell[];
  att?: AttResult;      // 🎓 an attestation test: score /100, verdict, next goal
};

let last: LastResult | null = null;
export const setLastResult = (r: LastResult) => { last = r; };
export const getLastResult = () => last;

// Time spent per quiz, summed across visits (so a resumed test reports its whole time).
const key = (id: string) => "sq_time_" + id;
export function addTime(id: string, seconds: number) {
  try {
    const prev = Number(localStorage.getItem(key(id)) || 0);
    localStorage.setItem(key(id), String(prev + seconds));
  } catch { /* storage off */ }
}
export function takeTime(id: string): number {
  try {
    const v = Number(localStorage.getItem(key(id)) || 0);
    localStorage.removeItem(key(id));
    return v;
  } catch {
    return 0;
  }
}
