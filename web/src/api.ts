import { tg } from "./tg";

export type Me = { id: number; first_name: string; language: "uz" | "ru" | "en"; balance_uzs: number; is_premium: boolean; registered: boolean;
  first_visit?: boolean };   // 🧭 never played Kunlik 10 and no app day before today: open Kunlik 10 first

export type LibraryTest = {
  quiz_id: string; title: string; total: number; created_at: string; is_owner: boolean;
  answered: number; correct: number; wrong: number; finished_at: string | null;
  last_activity: string; mistakes: number;
};
export type Collection = { id: string; title: string; total: number; parts: string[]; created_at: string; mine?: boolean; topics?: number };
/** 📑 A part's place in its topic (a file split by topic): i = topic index, tn of tparts. */
export type TopicPlace = { i: number; topic: string; tn: number; tparts: number };
/** 📚 One collection's screen: each part with my state; next = the part to go on with. */
export type CollectionPart = { quiz_id: string; n: number; size: number; from: number | null; to: number | null;
  answered: number; best: number | null; done: boolean } & Partial<TopicPlace>;
export type CollectionView = { id: string; title: string; total: number; time_per_question: number; is_owner: boolean;
  parts: CollectionPart[]; done: number; avg: number | null; next: string | null; topics?: number };
export type PartPosition = { id: string; title: string; n: number; parts: number; next: string | null;
  place?: TopicPlace | null; next_place?: TopicPlace | null };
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
export type FinishResult = { correct: number; wrong: number; skipped?: number; total: number; saved: boolean; attestation?: AttResult };
// 🎓 Teacher attestation (attestation_api.py)
export type AttSection = "mock" | "subject" | "standard" | "pedagogy";
export type AttCategory = "oliy" | "birinchi" | "ikkinchi" | "mutaxassis";
export type AttPart = "subject" | "standard" | "pedagogy";
export type AttVerdict = "up_oliy" | "keep_oliy" | "down_birinchi" | "up_birinchi" | "keep_birinchi" | "down_ikkinchi"
  | "up_ikkinchi" | "keep_ikkinchi" | "down_mutaxassis" | "keep_post" | "fail";
export type AttNext = { score: number; gap: number; verdict: AttVerdict };
export type AttResult = {
  subject: string; category: AttCategory | null; section: AttSection; correct: number; total: number;
  points: number; max_points: number; score: number; verdict: AttVerdict | null; next: AttNext | null;
  last: number | null; best: number; record: boolean; sections: Partial<Record<AttPart, [number, number]>> | null;
};
export type AttGroup = { subject: string; section: AttSection; tests: number; best: number; avg: number; last: number;
  trend: number[]; verdict: AttVerdict | null; next: AttNext | null };
export type AttOverview = {
  subjects: { key: string; uz: string; ru: string; en: string }[];
  categories: { key: AttCategory; thresholds: number[] }[];
  sections: { key: AttSection; n: number; seconds: number; points: number; price_uzs: number; parts: { key: AttPart; n: number }[] | null }[];
  free_first: boolean; daily_left: number; premium: boolean; balance_uzs: number; language: string;
  profile: { subject: string; category: AttCategory } | null;
  progress: { tests: number; groups: AttGroup[]; recent: { subject: string; section: AttSection; score: number; at: string }[] };
  ready: boolean;
  // 🎟 teacher pack (bot repo src/att_pack.py): tests left, chosen without enough balance (3 days), still to add
  pack?: { tests: number; price_uzs: number; each_uzs: number; credits: number; intent: boolean; need_uzs: number };
};
export type AttPackBuy = { ok: true; credits: number; balance_uzs: number }
  | { ok: false; reason: "balance"; balance_uzs: number; need_uzs: number };

export type AvtTicket = { ticket: number; quiz_id: string; questions: number; pictures: number; status: "passed" | "failed" | null };
export type Avtotest = {
  lang: "uz" | "ru"; questions: number; exam_size: number; exam_max_mistakes: number; seconds: number; tickets: AvtTicket[];
};

export type PremiumState = { active: boolean; end: string | null; daily_left: number; daily_total: number };
export type Plan = { key: "1_month" | "3_months" | "6_months" | "1_year"; months: number; price_uzs: number; full_uzs: number; discount_pct: number; per_month_uzs: number; best: boolean };
export type Streak = { current: number; best: number; today: boolean; week: { day: string; active: boolean; frozen?: boolean }[] };
export type GameBadge = { key: string; group: "learn" | "streak" | "create" | "level" | "duel" | "otm" | "kunlik"; stars: number; earned: boolean; secret?: boolean };
export type Rarity = "common" | "rare" | "epic" | "legend";
// 🛍 kind: use (freeze), frame (sold), earn (earn-only frame: have/need, until, closed), emoji (name emoji)
export type ShopItem = { id: string; kind: "use" | "frame" | "earn" | "emoji"; price: number; can_buy: boolean; held?: number; max?: number;
  frame?: number; emoji?: number; rarity?: Rarity; owned?: boolean; worn?: boolean;
  have?: number; need?: number; until?: string; closed?: boolean };
export type GameState = {
  xp: number; level: number; into: number; need: number; stars: number; freezes: number; frozen_today: string[];
  streak: Streak; gift: { claimed_today: boolean; step: number; rewards: number[] };
  badges: GameBadge[]; new_badges: string[]; level_up: boolean; frame: number; hidden: boolean; shop: ShopItem[];
  emoji?: number; new_frames?: number[]; uni?: string | null;
  place?: number; uni_place?: number;          // 🥇 live: this week's top 3 / member of a top 3 university (100+ ball)      // 😀 worn name emoji (0 none); 🏅 earn-only frames given just now
  // phase 2 (🏛 university rating, "Kunlik 10", reminders); phase2 false: none of it is shown
  phase2?: boolean; ball_today?: number; ball_cap?: number; university_id?: number | null; remind_off?: boolean;
};
export type University = { id: number; name: string; short: string; region: string; kind: string };
export type OtmRow = University & { rank: number; score: number; members: number; move?: number; new?: boolean };
export type Otm = {
  week_start: string; board: OtmRow[]; total: number; ball_today: number; ball_cap: number;
  mine: (University & { rank: number | null; score: number; members: number; set_at: string | null }) | null;
  // 🏆 this month's leaders (weekly board, monthly winners); null before the 2026-12-23 migration
  month?: { top: (University & { rank: number; score: number })[]; ends: string } | null;
  // friends who opened the bot from my link (+5 ⭐ each) / also picked my university (+50 ball each)
  invites?: { joined: number; picked: number; week?: number; week_cap?: number } | null;
  // 🎖 "Sertifikatgacha": ball to the month's top 3, my university's place if it's in the top 3
  cert?: { ball: number; top_gap: number; team_place: number | null; team_min: number } | null;
};
export type UniRequest = { name: string; short?: string | null; region: string; kind: "Davlat" | "Xususiy" | "Filial" | "Boshqa" };
export type OtmStudent = { pos: number; rank: number; first_name: string; ball: number; is_me: boolean; level: number; frame: number; emoji?: number; place?: number; uni_place?: number; can_open: boolean };
export type OtmPage = University & { rank: number | null; score: number; members: number; students: OtmStudent[] };
export type DailyPast = { choice: number; correct: boolean; counted: boolean; answer: number; explanation: string | null };
export type Daily = {
  day: string; lang: string; questions: { idx: number; question: string; options: string[] }[];
  answers: Record<string, DailyPast>; reported: number[];
};
// ⚔️ university duels: "won" / "lost" / "draw"; "alone": only I played (+15); "missed": only the rival played; "none": nobody
export type UdResult = "won" | "lost" | "draw" | "alone" | "missed" | "none";
export type UdItem = {
  id: number; side: "from" | "to"; expires_at: string; rival: string; rival_uni: string | null;
  my_done: boolean; rival_done: boolean; my_right: number; rival_right: number | null; total: number;
  ball: number; open: boolean; result: UdResult | null;
};
export type UdOverview = { items: UdItem[]; sent_today: number; limit: number; my_uni: { id: number; short: string; kind: string } | null };
export type UdView = {
  id: number; side: "from" | "to"; lang: string; expires_at: string;
  questions: { idx: number; question: string; options: string[] }[];
  answers: Record<string, { choice: number; correct: boolean; answer: number; explanation: string | null }>;
  me: { uni: string | null; done: boolean; right: number; ball: number };
  rival: { name: string; uni: string | null; done: boolean; right: number | null };
  settled: boolean; result: UdResult | null;
};
export type UdAnswer = {
  correct: boolean; answer: number; explanation: string | null; answered: number; right: number; total: number;
  done: boolean; result?: "won" | "lost" | "draw"; rival_right?: number; ball?: number;
};
export type DailyRival = { kind: "friend" | "random"; name: string; uni: string | null; right: number; total: number };
export type DailyReveal = {
  correct: boolean; answer: number; explanation: string | null; counted: boolean; ball_added: number;
  answered: number; right: number; total: number;
};
export type WeekPlan = { key: "1_week"; days: number; price_uzs: number };
export type GiftResult = { claimed: boolean; step: number; stars_added: number; freeze_added: number; stars: number; freezes: number };
export type Profile = {
  balance_uzs: number; premium: PremiumState; streak: Streak;
  totals: { attempts: number; answered: number; correct: number; accuracy: number | null; created: number };
  // 🎁 invite a friend: both get a free quiz when the friend makes their first one (bot src/referral.py)
  invite?: { start: string; joined: number; rewarded: number; max: number; reward_uzs: number };
};
export type LeaderRow = {
  rank: number; first_name: string; correct: number; answered: number; is_me: boolean;
  // with the game on: place in the list (for the card), level, frame, whether the card opens
  pos?: number; level?: number; frame?: number; emoji?: number; place?: number; uni_place?: number; can_open?: boolean;
  move?: number; new?: boolean;      // ▲▼ places since yesterday (this week); new: not on the board yesterday
  recent?: number;                    // ball added in the last ~3 hours (only when above 0)
  ball?: number;                      // this week's ball: the board is ranked by it (2026-12-28)
  uni?: string;                       // the player's university (short name), when picked
};
/** 👥 the players tab's monthly card: the month's top 3 students (personal certificates),
 *  my gap to them (with a university picked), the weekly top 3 prize. */
export type PlayersMonth = {
  top: { rank: number; first_name: string; ball: number; uni: string | null }[];
  ends: string; has_uni: boolean; week_stars: number[];
  cert: { ball: number; top_gap: number; team_place: number | null; team_min: number } | null;
};
export type PlayerCard = {
  first_name: string; is_me: boolean; rank: number; correct: number; level: number; into: number; need: number;
  frame: number; emoji?: number; place?: number; uni_place?: number; streak: { current: number; best: number }; badges: string[]; badges_total: number;
};
export type Flashcard = { idx: number; question: string; answers: string[]; explanation: string | null; has_image: boolean };

export type CreateOptions = {
  balance_uzs: number; premium: boolean; free_now: boolean; intro_left: number; daily_left: number;
  counts: number[]; default_questions: number; default_time: number; language: string;
  price_small_uzs: number; price_large_uzs: number; price_small_max: number;
  max_upload_mb: number; exts: string[];
};
export type SplitResult = {
  total: number; price_uzs: number; format: string | null; guessed: boolean; no_answer: number; atlas: boolean;
  sizes: { size: number; parts: number }[];
  topics?: { name: string; size: number }[];
  collection_id?: string | null; parts?: { quiz_id: string; size: number; topic?: string | null }[];
};
export type Job = {
  status: "queued" | "processing" | "parsed" | "done" | "failed"; error: string | null; quiz_id: string | null;
  kind?: string; stage?: string; result?: SplitResult | null;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** The bot's "Ilovada ochish" keyboard button opens /app/?t=<signed token>: keyboard-button
 *  Mini Apps may get no initData. Kept for the session, the hash routes drop nothing. */
export const appToken = new URLSearchParams(location.search).get("t") || "";

function authHeader(): string {
  if (tg?.initData) return "tma " + tg.initData;
  if (appToken) return "tok " + appToken;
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

/** 🎆 My 2026 (GET /api/wrapped, wrapped_api.public). days: 365 chars "0"-"4", one per day from 1 Jan. */
export type Wrapped = {
  quizzes: number; questions: number; correct: number; accuracy: number; minutes: number; active_days: number;
  best_day: string | null; best_day_n: number; best_month: number; months: number[]; days: string;
  subjects: { title: string; n: number }[]; created: number; reach: number; joined: string | null;
  top_pct: number | null; players: number; community: { players: number; quizzes: number; questions: number } | null;
  share_link: string;
};

export const api = {
  me: () => call<Me>("GET", "/me"),
  wrapped: () => call<Wrapped>("GET", "/wrapped"),
  wrappedShare: (slide: string, lang: string, demo: boolean) => call<{ url: string }>("POST", "/wrapped/share", { slide, lang, demo }),
  library: () => call<Library>("GET", "/library"),
  quiz: (id: string) => call<Quiz>("GET", `/quiz/${encodeURIComponent(id)}`),
  collection: (id: string) => call<CollectionView>("GET", `/collection/${encodeURIComponent(id)}`),
  partOf: (quizId: string) => call<{ collection: PartPosition | null }>("GET", `/quiz/${encodeURIComponent(quizId)}/collection`),
  answer: (id: string, idx: number, choice: number[]) => call<Reveal>("POST", `/quiz/${encodeURIComponent(id)}/answer`, { idx, choice }),
  finish: (id: string, time_spent: number) => call<FinishResult>("POST", `/quiz/${encodeURIComponent(id)}/finish`, { time_spent }),
  reset: (id: string, shuffle: boolean) => call<{ ok: true }>("POST", `/quiz/${encodeURIComponent(id)}/reset`, { shuffle }),
  mistakes: (quizId?: string) => call<{ items: Question[] }>("GET", "/mistakes" + (quizId ? `?quiz_id=${encodeURIComponent(quizId)}` : "")),
  mistakeAnswer: (quiz_id: string, q_key: string, choice: number[]) => call<Reveal>("POST", "/mistakes/answer", { quiz_id, q_key, choice }),
  att: () => call<AttOverview>("GET", "/att"),
  attJob: (body: { subject: string; category: AttCategory; section: AttSection }) => call<{ job_id: string }>("POST", "/att/job", body),
  attPack: () => call<AttPackBuy>("POST", "/att/pack"),
  createOptions: () => call<CreateOptions>("GET", "/create/options"),
  createTopic: (body: { topic: string; questions: number; lang: string; quiz_time: number }) =>
    call<{ job_id: string }>("POST", "/create/topic", body),
  job: (id: string) => call<Job>("GET", `/create/jobs/${encodeURIComponent(id)}`),
  splitConfirm: (id: string, body: { batch_size: number; quiz_time: number; title: string; randomize: string }) =>
    call<{ job_id: string }>("POST", `/split/${encodeURIComponent(id)}/confirm`, body),
  splitToAi: (id: string, body: { questions: number; lang: string; quiz_time: number }) =>
    call<{ job_id: string }>("POST", `/split/${encodeURIComponent(id)}/ai`, body),
  battle: (quiz_id: string, mode: "team" | "duel" = "team") => call<{ room_id: string }>("POST", "/battle", { quiz_id, mode }),
  createQuiz: (body: { title: string; quiz_time: number; questions: { question: string; options: string[]; correct: number }[] }) =>
    call<{ id: string; questions: number }>("POST", "/quizzes", body),
  avtotest: (lang: string) => call<Avtotest>("GET", `/avtotest?lang=${encodeURIComponent(lang)}`),
  premium: () => call<PremiumState & { plans: Plan[]; week?: WeekPlan | null }>("GET", "/premium"),
  profile: () => call<Profile>("GET", "/profile"),
  leaderboard: () => call<{ week_start: string; rows: LeaderRow[]; month?: PlayersMonth | null }>("GET", "/leaderboard"),
  decks: () => call<{ decks: { quiz_id: string; title: string; total: number; last_activity: string | null }[] }>("GET", "/flashcards"),
  flashcards: (id: string) => call<{ id: string; title: string; cards: Flashcard[] }>("GET", `/flashcards/${encodeURIComponent(id)}`),
  game: () => call<GameState>("GET", "/game"),
  gift: () => call<GiftResult>("POST", "/game/gift"),
  buy: (item: string) => call<{ ok: true; stars: number }>("POST", "/game/buy", { item }),
  player: (pos: number, name: string) => call<PlayerCard>("GET", `/game/player/${pos}?name=${encodeURIComponent(name)}`),
  // 🖼 profile photos of the board / a university's students, keyed by pos (no photo: no key)
  boardAvatars: () => call<{ items: Record<string, string> }>("GET", "/game/avatars"),
  otmAvatars: (id: number) => call<{ items: Record<string, string> }>("GET", `/game/otm/${id}/avatars`),
  // 📈 counts for the owner's /app_stats (once a day per user on the server; no answer needed)
  seen: (what: "rating" | "uni_prompt" | "first_visit" | "first_ball" | "first_ball_go" | "s_daily") => call<{ ok: true }>("POST", "/game/seen", { what }),
  privacy: (hidden: boolean) => call<{ hidden: boolean }>("POST", "/game/privacy", { hidden }),
  wearFrame: (frame: number) => call<{ ok: true; frame: number }>("POST", "/game/frame", { frame }),
  wearEmoji: (emoji: number) => call<{ ok: true; emoji: number }>("POST", "/game/emoji", { emoji }),
  universities: (want?: number) => call<{ items: University[] }>("GET", `/game/universities${want ? `?want=${want}` : ""}`),
  // 🏛 "my university isn't in the list": an admin adds it from the bot
  uniRequest: (body: UniRequest) => call<{ ok: boolean; reason?: "limit" | "duplicate" | "exists" | "failed"; university_id?: number }>("POST", "/game/university/request", body),
  setUniversity: (id: number) => call<{ ok: true; university_id: number; next_change_at: string | null; invite_bonus?: number }>("POST", "/game/university", { id }),
  // 📣 the start argument of my "join my university" link (ball only when a friend joins)
  otmInvite: () => call<{ start: string }>("POST", "/game/otm/invite"),
  otm: () => call<Otm>("GET", "/game/otm"),
  otmPage: (id: number) => call<OtmPage>("GET", `/game/otm/${id}`),
  otmPlayer: (id: number, pos: number, name: string) => call<PlayerCard>("GET", `/game/otm/${id}/player/${pos}?name=${encodeURIComponent(name)}`),
  daily: () => call<Daily>("GET", "/game/daily"),
  dailyAnswer: (lang: string, idx: number, choice: number) => call<DailyReveal>("POST", "/game/daily/answer", { lang, idx, choice }),
  dailyReport: (lang: string, idx: number) => call<{ ok: true }>("POST", "/game/daily/report", { lang, idx }),
  dailyRival: () => call<{ rival: DailyRival | null }>("GET", "/game/daily/rival"),
  dailyChallenge: () => call<{ start: string }>("POST", "/game/daily/challenge"),
  udOverview: () => call<UdOverview>("GET", "/game/uniduel"),
  udCreate: (to_uni: number) => call<{ id: number; rival: string; rival_uni: string | null }>("POST", "/game/uniduel", { to_uni }),
  udView: (id: number) => call<UdView>("GET", `/game/uniduel/${id}`),
  udAnswer: (id: number, idx: number, choice: number) => call<UdAnswer>("POST", `/game/uniduel/${id}/answer`, { idx, choice }),
  remind: (off: boolean) => call<{ remind_off: boolean }>("POST", "/game/remind", { off }),
  avtotestExam: (lang: string) => call<{ quiz_id: string }>("POST", "/avtotest/exam", { lang }),
};

/** A question's picture as an object URL (the endpoint needs the auth header, so no plain <img src>). */
export async function imageUrl(path: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch("/api" + path, { headers: { Authorization: authHeader() } });
  } catch {
    throw new ApiError(0, "offline");
  }
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  return URL.createObjectURL(await res.blob());
}

/** multipart upload with progress (fetch has no upload progress). */
export function uploadForQuiz(file: File, fields: Record<string, string | number>,
                              onProgress: (fraction: number) => void, path = "/create/file"): Promise<{ job_id: string }> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);
    for (const [k, v] of Object.entries(fields)) form.append(k, String(v));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api" + path);
    const auth = authHeader();
    if (auth) xhr.setRequestHeader("Authorization", auth);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    xhr.onerror = () => reject(new ApiError(0, "offline"));
    xhr.onload = () => {
      let body: { job_id?: string; detail?: unknown } = {};
      try { body = JSON.parse(xhr.responseText); } catch { /* not json */ }
      if (xhr.status >= 200 && xhr.status < 300 && body.job_id) resolve({ job_id: body.job_id });
      else reject(new ApiError(xhr.status, typeof body.detail === "string" ? body.detail : xhr.statusText));
    };
    xhr.send(form);
  });
}
