import { tg } from "./tg";

export type Me = { id: number; first_name: string; language: "uz" | "ru" | "en"; balance_uzs: number; is_premium: boolean; registered: boolean };

export type LibraryTest = {
  quiz_id: string; title: string; total: number; created_at: string; is_owner: boolean;
  answered: number; correct: number; wrong: number; finished_at: string | null;
  last_activity: string; mistakes: number;
};
export type Collection = { id: string; title: string; total: number; parts: string[]; created_at: string };
export type Library = { continue: LibraryTest | null; tests: LibraryTest[]; collections: Collection[]; mistakes_total: number };

export type Question = {
  idx: number; question: string; options: string[]; multiple: boolean; has_image: boolean;
  answer?: number[]; correct?: number[]; explanation?: string | null;
  // mistakes review only
  quiz_id?: string; q_key?: string; quiz_title?: string | null; wrong_count?: number;
};
export type Quiz = {
  id: string; title: string; time_per_question: number; is_owner: boolean; questions: Question[];
  progress: { current_idx: number; correct: number; wrong: number; shuffled: boolean; finished_at: string | null };
};
export type Reveal = { is_correct: boolean; correct: number[]; explanation: string | null; counted?: boolean };
export type FinishResult = { correct: number; wrong: number; skipped?: number; total: number; saved: boolean };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function authHeader(): string {
  if (tg?.initData) return "tma " + tg.initData;
  // Local development only (server must run with ALLOW_UNVERIFIED_INIT_DATA=1): /app/?dev=123
  const dev = new URLSearchParams(location.search).get("dev");
  return dev ? "dev " + dev : "";
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch("/api" + path, {
      method,
      headers: { Authorization: authHeader(), ...(body ? { "Content-Type": "application/json" } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "offline");
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : msg;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  me: () => call<Me>("GET", "/me"),
  library: () => call<Library>("GET", "/library"),
  quiz: (id: string) => call<Quiz>("GET", `/quiz/${encodeURIComponent(id)}`),
  answer: (id: string, idx: number, choice: number[]) => call<Reveal>("POST", `/quiz/${encodeURIComponent(id)}/answer`, { idx, choice }),
  finish: (id: string, time_spent: number) => call<FinishResult>("POST", `/quiz/${encodeURIComponent(id)}/finish`, { time_spent }),
  reset: (id: string, shuffle: boolean) => call<{ ok: true }>("POST", `/quiz/${encodeURIComponent(id)}/reset`, { shuffle }),
  mistakes: (quizId?: string) => call<{ items: Question[] }>("GET", "/mistakes" + (quizId ? `?quiz_id=${encodeURIComponent(quizId)}` : "")),
  mistakeAnswer: (quiz_id: string, q_key: string, choice: number[]) => call<Reveal>("POST", "/mistakes/answer", { quiz_id, q_key, choice }),
  createQuiz: (body: { title: string; quiz_time: number; questions: { question: string; options: string[]; correct: number }[] }) =>
    call<{ id: string; questions: number }>("POST", "/quizzes", body),
};
