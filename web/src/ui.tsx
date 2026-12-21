import { useEffect, useState } from "react";

// Line icons (lucide shapes), one size and stroke everywhere.
const paths: Record<string, string[]> = {
  gem: ["M6 3h12l4 6-10 13L2 9z", "M11 3 8 9l4 13 4-13-3-6", "M2 9h20"],
  user: ["M19,21v-2a4,4,0,0,0,-4,-4H9a4,4,0,0,0,-4,4v2", "M8,7a4,4,0,1,0,8,0a4,4,0,1,0,-8,0"],
  flame: ["M12,22a7,7,0,0,0,7,-7c0,-3,-2,-5,-4,-7c0,2,-1,3,-2,3c0,-3,-1,-6,-4,-9c0,4,-4,6,-4,13a7,7,0,0,0,7,7z"],
  cards: ["M8,8h12a2,2,0,0,1,2,2v10a2,2,0,0,1,-2,2H8a2,2,0,0,1,-2,-2V10a2,2,0,0,1,2,-2z", "M4,16V4a2,2,0,0,1,2,-2h12"],
  trophy: ["M7 4h10v5a5 5 0 0 1-10 0z", "M7 6H4v1a3 3 0 0 0 3 3", "M17 6h3v1a3 3 0 0 1-3 3", "M12 14v4", "M8 21h8", "M9 18h6v3H9z"],
  book: ["M4 19.5V5a2 2 0 0 1 2-2h13v16H6.5a2.5 2.5 0 0 0 0 5H19"],
  plusSquare: ["M8 3h8a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5V8a5 5 0 0 1 5-5z", "M12 8v8", "M8 12h8"],
  plus: ["M12 5v14", "M5 12h14"],
  x: ["M18 6 6 18", "M6 6l12 12"],
  back: ["m15 18-6-6 6-6"],
  chevron: ["m9 18 6-6-6-6"],
  down: ["m6 9 6 6 6-6"],
  up: ["m18 15-6-6-6 6"],
  rotate: ["M3 12a9 9 0 1 0 3-6.7L3 8", "M3 3v5h5"],
  search: ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z", "m20 20-3.5-3.5"],
  shuffle: ["M2 18h1.4c1.3 0 2.5-.6 3.3-1.7l6.1-8.6c.8-1.1 2-1.7 3.3-1.7H22", "m18 2 4 4-4 4", "M2 6h1.9c1.5 0 2.9.9 3.6 2.2", "M22 18h-5.9c-1.3 0-2.6-.7-3.3-1.8l-.5-.8", "m18 14 4 4-4 4"],
  upload: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "m17 8-5-5-5 5", "M12 3v12"],
  chat: ["M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
  pen: ["M12 20h9", "M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"],
  users: ["M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2", "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "M22 21v-2a4 4 0 0 0-3-3.9", "M16 3.1a4 4 0 0 1 0 7.8"],
  external: ["M7 17 17 7", "M7 7h10v10"],
  send: ["m22 2-7 20-4-9-9-4z", "M22 2 11 13"],
  trash: ["M3 6h18", "M8 6V4h8v2", "M6 6l1 14h10l1-14"],
  image: ["M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M9 10a1 1 0 1 0 0-2 1 1 0 0 0 0 2z", "m21 15-5-5L5 21"],
  check: ["M20 6 9 17l-5-5"],
  play: ["M7,4v16l13,-8z"],
  file: ["M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z", "M14 3v6h6"],
  alert: ["M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z", "M12 8v4", "M12 16h.01"],
};
export type IconName = keyof typeof paths;

export function Icon({ name, size }: { name: IconName; size?: number }) {
  return (
    <svg className="ico" viewBox="0 0 24 24" aria-hidden="true" style={size ? { width: size, height: size } : undefined}>
      {paths[name].map((d, i) => <path key={i} d={d} />)}
    </svg>
  );
}

// ── tiny global toast ──
type ToastKind = "ok" | "bad" | "info";
let pushToast: (msg: string, kind: ToastKind) => void = () => {};
export function toast(msg: string, kind: ToastKind = "info") {
  pushToast(msg, kind);
}
export function ToastHost() {
  const [state, setState] = useState<{ msg: string; kind: ToastKind; show: boolean }>({ msg: "", kind: "info", show: false });
  useEffect(() => {
    let timer = 0;
    pushToast = (msg, kind) => {
      setState({ msg, kind, show: true });
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setState((s) => ({ ...s, show: false })), 2600);
    };
    return () => window.clearTimeout(timer);
  }, []);
  return <div role="status" aria-live="polite" className={`toast ${state.kind} ${state.show ? "show" : ""}`}>{state.msg}</div>;
}

export function Spinner() {
  return <div className="spinner" role="progressbar" aria-label="…" />;
}

export const LETTERS = "ABCDEFGHIJ";
