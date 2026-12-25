// 🎆 2026 year-in-review as a full-screen story (bot repo ADR 0024). Opened from the bot's teaser
// ("🎆 Ilovada ochish", ?s=wrapped) or /wrapped_preview demo (?s=wrapped_demo, sample numbers).
// Tap right: next, tap left: back, hold: pause. Each slide plays for SLIDE_MS; the last one stays.
// Numbers count up, the calendar lights up day by day, the family card snows.
// Seasonal (30 Dec - 15 Jan): its texts live here, not in i18n.ts, and go away with the screen.
import { useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { api, ApiError, type Me, type Wrapped as W } from "../api";
import { getLang, type Lang } from "../i18n";
import { canShareStory, haptic, openTelegram, shareStory, tg } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { go } from "../router";

const SLIDE_MS = 6500;
const FAMILY_MIN = 20;          // same as the bot's cards: a "family" of 3 testers is not a story
const RANK_MAX = 50, RANK_MIN_PLAYERS = 20;

const TXT = {
  uz: {
    sticker: "Yil yakuni", kicker: "SimpleQuizzer bilan", title: "2026-yilingiz",
    sub: "{name}, bu yil bilim yo'lingizda nimalar bo'ldi — ko'ring", tap: "Bosing",
    thisYear: "Bu yil siz", quizzes: "ta quiz yechdingiz", questions: "savol", correct: "to'g'ri javob",
    time: "bilim olishga", h: "{h} soat", hm: "{h} soat {m} daq", m: "{m} daqiqa", accuracy: "aniqlik",
    acc: ["O'sish yo'lidasiz", "Kuchli natija", "Ajoyib aniqlik!"],
    calTitle: "Yilingiz kunma-kun", bestDay: "Eng faol kun", bestDayN: "{n} ta quiz", bestMonth: "Eng faol oy",
    activeDays: "faol kun", less: "kam", more: "ko'p",
    subjects: "Sevimli mavzularingiz", times: "{n} marta",
    rankTitle: "Eng faol", rankLine: "Har 100 o'quvchidan siz eng yaxshi {p} tasi qatoridasiz",
    rankSub: "{n} nafar o'quvchi orasida, to'g'ri javoblar soni bo'yicha",
    creator: "Siz ham ustozsiz", created: "ta quiz yaratdingiz", reach: "{r} kishi ularni yechdi",
    famKicker: "Bizning oila", famTitle: "Siz SimpleQuizzer oilasidasiz", famPlayers: "o'quvchi",
    famQuizzes: "ta quiz yechildi", famQuestions: "ta savolga javob berildi",
    mine: "Ulardan {q} tasi — sizniki", minePct: "Ulardan {q} tasi — sizniki ({p}%)",
    thanks: "Biz bilan birga bo'lganingiz uchun rahmat! 2027-yilda ham birgamiz.", wish: "Yangi yil muborak!",
    shareTitle: "Ulashish", toStory: "Storyga joylash", toChat: "Do'stga yuborish", cancel: "Bekor qilish",
    making: "Rasm tayyorlanmoqda…", shareErr: "Rasmni tayyorlab bo'lmadi. Do'stga yuborib ko'ring",
    shCover: "SimpleQuizzer bilan 2026-yilim 🎆", shNumbers: "2026-yilda {q} ta quiz yechdim va {c} ta to'g'ri javob berdim 💪",
    shCalendar: "2026-yilda {n} kun bilim oldim 📅", shSubjects: "2026-yildagi sevimli mavzum: {s} 📚",
    shRank: "Eng faol {p}% o'quvchilar qatoridaman 🏆", shCreator: "{n} ta quiz yaratdim, ularni {r} kishi yechdi ✍️",
    shFamily: "{p} kishilik SimpleQuizzer oilasidaman ❤️ Yangi yil muborak!",
    endTitle: "Mening 2026-yilim", share: "Do'stlarga ulashish", again: "Boshidan ko'rish", close: "Yopish",
    chatHint: "Rasmlar kerakmi? Chatdagi «📸 Shu yerda ko'rish» tugmasini bosing",
    shareText: "Mening 2026-yilim SimpleQuizzer'da: {q} ta quiz, {c} ta to'g'ri javob! 🎆 Sen ham sinab ko'r:",
    sQuizzes: "quiz", sCorrect: "to'g'ri javob", sDays: "faol kun", sTop: "Sevimli mavzu", sRank: "Eng faol {p}%",
    soon: "2026-yil yakunlari 30-dekabr kuni ochiladi", closed: "2026-yil yakunlari yopildi. Yangi yilda ko'rishguncha!",
    empty: "2026-yilda hali quiz yechmagansiz. Bitta quiz yeching va qayting!", error: "Yuklab bo'lmadi",
    offline: "Internet yo'q", retry: "Qayta urinish", home: "Kutubxonaga", next: "Keyingisi", prev: "Oldingisi",
    mln: "mln", hours: "soat", mins: "daqiqa",
    short: ["Yan", "Fev", "Mar", "Apr", "May", "Iyn", "Iyl", "Avg", "Sen", "Okt", "Noy", "Dek"],
    months: ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"],
    day: (d: number, m: number) => `${d}-${TXT.uz.monthsLow[m]}`,
    monthsLow: ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"],
  },
  ru: {
    sticker: "Итоги года", kicker: "Вместе с SimpleQuizzer", title: "Ваш 2026 год",
    sub: "{name}, посмотрите, каким был ваш путь к знаниям", tap: "Нажмите",
    thisYear: "В этом году", quizzes: "квизов решено", questions: "вопросов", correct: "верных ответов",
    time: "на учёбу", h: "{h} ч", hm: "{h} ч {m} мин", m: "{m} мин", accuracy: "точность",
    acc: ["Вы на пути роста", "Сильный результат", "Блестящая точность!"],
    calTitle: "Ваш год по дням", bestDay: "Самый активный день", bestDayN: "квизов: {n}", bestMonth: "Лучший месяц",
    activeDays: "активных дней", less: "меньше", more: "больше",
    subjects: "Ваши любимые темы", times: "{n} раз",
    rankTitle: "Топ", rankLine: "Из каждых 100 участников вы среди {p} лучших",
    rankSub: "среди {n} участников, по числу верных ответов",
    creator: "Вы ещё и автор", created: "квизов создано", reach: "Их решили {r} человек",
    famKicker: "Наша семья", famTitle: "Вы в семье SimpleQuizzer", famPlayers: "участников",
    famQuizzes: "квизов решено", famQuestions: "ответов на вопросы",
    mine: "{q} из них — ваши", minePct: "{q} из них — ваши ({p}%)",
    thanks: "Спасибо, что были с нами! В 2027 году — снова вместе.", wish: "С Новым годом!",
    shareTitle: "Поделиться", toStory: "Выложить в историю", toChat: "Отправить другу", cancel: "Отмена",
    making: "Готовим картинку…", shareErr: "Не удалось сделать картинку. Попробуйте отправить другу",
    shCover: "Мой 2026 год с SimpleQuizzer 🎆", shNumbers: "В 2026 году я решил(а) {q} квизов и дал(а) {c} верных ответов 💪",
    shCalendar: "В 2026 году я учился(ась) {n} дней 📅", shSubjects: "Моя любимая тема 2026 года: {s} 📚",
    shRank: "Я в числе {p}% самых активных 🏆", shCreator: "Я создал(а) {n} квизов, их решили {r} человек ✍️",
    shFamily: "Я в семье SimpleQuizzer из {p} человек ❤️ С Новым годом!",
    endTitle: "Мой 2026 год", share: "Поделиться с друзьями", again: "Смотреть сначала", close: "Закрыть",
    chatHint: "Нужны картинки? Нажмите «📸 Показать здесь» в чате",
    shareText: "Мой 2026 год в SimpleQuizzer: {q} квизов, {c} верных ответов! 🎆 Попробуй и ты:",
    sQuizzes: "квизов", sCorrect: "верных ответов", sDays: "активных дней", sTop: "Любимая тема", sRank: "Топ-{p}%",
    soon: "Итоги 2026 года откроются 30 декабря", closed: "Итоги 2026 года закрыты. До встречи в новом году!",
    empty: "В 2026 году вы ещё не решали квизы. Решите один и возвращайтесь!", error: "Не удалось загрузить",
    offline: "Нет интернета", retry: "Повторить", home: "В библиотеку", next: "Дальше", prev: "Назад",
    mln: "млн", hours: "часов", mins: "минут",
    short: ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"],
    months: ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
    day: (d: number, m: number) => `${d} ${TXT.ru.monthsLow[m]}`,
    monthsLow: ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
  },
  en: {
    sticker: "Year in review", kicker: "With SimpleQuizzer", title: "Your 2026",
    sub: "{name}, here is how your year of learning went", tap: "Tap",
    thisYear: "This year you", quizzes: "quizzes solved", questions: "questions", correct: "right answers",
    time: "learning", h: "{h} h", hm: "{h} h {m} min", m: "{m} min", accuracy: "accuracy",
    acc: ["Growing every day", "Strong result", "Brilliant accuracy!"],
    calTitle: "Your year, day by day", bestDay: "Busiest day", bestDayN: "{n} quizzes", bestMonth: "Best month",
    activeDays: "active days", less: "less", more: "more",
    subjects: "Your top subjects", times: "{n} times",
    rankTitle: "Top", rankLine: "Out of every 100 players, you are among the best {p}",
    rankSub: "of {n} players, by right answers",
    creator: "You teach, too", created: "quizzes created", reach: "{r} people solved them",
    famKicker: "Our family", famTitle: "You are part of the SimpleQuizzer family", famPlayers: "learners",
    famQuizzes: "quizzes solved", famQuestions: "questions answered",
    mine: "{q} of them were yours", minePct: "{q} of them were yours ({p}%)",
    thanks: "Thank you for being with us! Together again in 2027.", wish: "Happy New Year!",
    shareTitle: "Share", toStory: "Post to Story", toChat: "Send to a friend", cancel: "Cancel",
    making: "Making the picture…", shareErr: "Could not make the picture. Try sending it to a friend",
    shCover: "My 2026 with SimpleQuizzer 🎆", shNumbers: "In 2026 I solved {q} quizzes and gave {c} right answers 💪",
    shCalendar: "I learned on {n} days in 2026 📅", shSubjects: "My favourite topic of 2026: {s} 📚",
    shRank: "I'm in the top {p}% most active 🏆", shCreator: "I made {n} quizzes and {r} people solved them ✍️",
    shFamily: "I'm one of {p} people in the SimpleQuizzer family ❤️ Happy New Year!",
    endTitle: "My 2026", share: "Share with friends", again: "Watch again", close: "Close",
    chatHint: "Want the pictures? Tap «📸 Show here» in the chat",
    shareText: "My 2026 on SimpleQuizzer: {q} quizzes, {c} right answers! 🎆 Try it yourself:",
    sQuizzes: "quizzes", sCorrect: "right answers", sDays: "active days", sTop: "Top subject", sRank: "Top {p}%",
    soon: "The 2026 review opens on 30 December", closed: "The 2026 review is closed. See you next year!",
    empty: "You have not solved a quiz in 2026 yet. Solve one and come back!", error: "Could not load",
    offline: "No internet", retry: "Retry", home: "To the library", next: "Next", prev: "Back",
    mln: "M", hours: "hours", mins: "minutes",
    short: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    months: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    day: (d: number, m: number) => `${TXT.en.months[m].slice(0, 3)} ${d}`,
    monthsLow: [] as string[],
  },
};
type Txt = (typeof TXT)["uz"];

function fill(s: string, v: Record<string, string | number>): string {
  return Object.entries(v).reduce((a, [k, x]) => a.split(`{${k}}`).join(String(x)), s);
}
const num = (n: number) => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
function compact(n: number, tx: Txt, lang: Lang): string {
  if (n < 1_000_000) return num(n);
  const v = (n / 1_000_000).toFixed(1).replace(/\.0$/, "");
  return `${lang === "en" ? v : v.replace(".", ",")}\u00a0${tx.mln}`;
}
/** The time tile: a number that fits the tile, the unit goes into the label. */
function timeParts(min: number, tx: Txt): [string, string] {
  const h = Math.floor(min / 60);
  return h ? [num(h), `${tx.hours} ${tx.time}`] : [num(min), `${tx.mins} ${tx.time}`];
}
const reduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Counts from 0 to `to` once the slide is shown (ease-out). */
function Count({ to, ms = 1400, fmt = num }: { to: number; ms?: number; fmt?: (n: number) => string }) {
  const [v, setV] = useState(reduced() ? to : 0);
  useEffect(() => {
    if (reduced()) return setV(to);
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / ms);
      setV(to * (1 - Math.pow(1 - k, 3)));
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [to, ms]);
  return <>{fmt(v)}</>;
}

// ── demo numbers (?s=wrapped_demo): the same story as the bot's /wrapped_preview demo ──
function demoDays(): string {
  let seed = 2026;
  const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
  const p = [0, 0, 0.25, 0.35, 0.7, 0.3, 0.15, 0.25, 0.55, 0.6, 0.5, 0.45];
  let out = "";
  for (let i = 0; i < 365; i++) {
    const m = new Date(Date.UTC(2026, 0, 1 + i)).getUTCMonth();
    out += rnd() < p[m] ? String(Math.min(4, 1 + Math.floor(rnd() * 4))) : "0";
  }
  return out.slice(0, 129) + "4" + out.slice(130);
}
const DEMO_DAYS = demoDays();
export const DEMO: W = {
  quizzes: 148, questions: 3120, correct: 2604, accuracy: 83, minutes: 1745,
  active_days: [...DEMO_DAYS].filter((c) => c !== "0").length,
  best_day: "2026-05-10", best_day_n: 14, best_month: 5, months: [0, 0, 6, 11, 31, 9, 4, 7, 22, 26, 18, 14], days: DEMO_DAYS,
  subjects: [{ title: "Oila kodeksi", n: 22 }, { title: "O'zbekiston tarixi", n: 17 }, { title: "Ingliz tili B2", n: 9 }],
  created: 12, reach: 431, joined: "2026-03-05", top_pct: 4, players: 18234,
  community: { players: 18234, quizzes: 1214560, questions: 21873400 },
  share_link: "https://t.me/SimpleQuizzer_bot?start=src_wrapped2026",
};

type Kind = "cover" | "numbers" | "calendar" | "subjects" | "rank" | "family" | "end";

function slidesFor(d: W): Kind[] {
  const out: Kind[] = ["cover", "numbers", "calendar"];
  if (d.subjects.length) out.push("subjects");
  if (d.created > 0 || showRank(d)) out.push("rank");
  if ((d.community?.players ?? 0) >= FAMILY_MIN) out.push("family");
  out.push("end");
  return out;
}
const showRank = (d: W) => d.top_pct != null && d.top_pct <= RANK_MAX && d.players >= RANK_MIN_PLAYERS;

function useUnbounded() {
  useEffect(() => {
    if (document.getElementById("wr-font")) return;
    const l = document.createElement("link");
    l.id = "wr-font";
    l.rel = "stylesheet";
    l.href = "https://fonts.googleapis.com/css2?family=Unbounded:wght@700;900&display=swap";
    document.head.appendChild(l);
  }, []);
}

export default function Wrapped({ me, demo }: { me: Me; demo: boolean }) {
  const lang = getLang();
  const tx = TXT[lang] ?? TXT.uz;
  const [data, setData] = useState<W | null>(demo ? DEMO : null);
  const [err, setErr] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  useUnbounded();

  useEffect(() => {
    if (demo) return;
    setErr(null);
    api.wrapped().then(setData).catch((e: ApiError) =>
      setErr(e.status === 409 ? (e.message === "closed" ? "closed" : "soon") : e.status === 0 ? "offline" : "error"));
  }, [demo, round]);

  useEffect(() => {                         // a story swipes sideways: keep Telegram from closing on a swipe
    try { tg?.disableVerticalSwipes?.(); } catch { /* older clients */ }
    return () => { try { tg?.enableVerticalSwipes?.(); } catch { /* older clients */ } };
  }, []);

  if (err || (data && data.quizzes === 0)) {
    const msg = err ? (tx as Record<string, unknown>)[err] as string : tx.empty;
    return (
      <div className="wr wr-s-cover wr-msg">
        <p className="wr-h2">{msg}</p>
        {err === "error" || err === "offline"
          ? <button className="wr-btn" onClick={() => setRound((r) => r + 1)}>{tx.retry}</button>
          : <button className="wr-btn" onClick={() => go({ name: "library" }, true)}>{tx.home}</button>}
      </div>
    );
  }
  if (!data) return <div className="wr wr-s-cover wr-msg"><Spinner /></div>;
  return <Story d={data} tx={tx} lang={lang} name={(me.first_name || "").slice(0, 24)} demo={demo} />;
}

function Story({ d, tx, lang, name, demo }: { d: W; tx: Txt; lang: Lang; name: string; demo: boolean }) {
  const slides = useMemo(() => slidesFor(d), [d]);
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const [dir, setDir] = useState<1 | -1>(1);
  const held = useRef<{ t: number; timer?: number }>({ t: 0 });
  const last = i === slides.length - 1;

  const move = (to: number) => {
    const n = Math.max(0, Math.min(slides.length - 1, to));
    if (n !== i) haptic.select();
    setDir(n >= i ? 1 : -1);
    setI(n);
  };
  const down = () => {
    held.current.t = performance.now();
    held.current.timer = window.setTimeout(() => setPaused(true), 220);
  };
  const up = () => {
    window.clearTimeout(held.current.timer);
    setPaused(false);
  };
  const tap = (dir: 1 | -1) => {
    if (performance.now() - held.current.t > 300) return;     // that was a hold (pause), not a tap
    move(i + dir);
  };

  const kind = slides[i];
  const [sheet, setSheet] = useState(false);
  const [making, setMaking] = useState(false);
  const story = canShareStory();
  const stop = (e: { stopPropagation(): void }) => e.stopPropagation();   // taps on share never move or pause the story

  /** What the slide says, as one line for a chat message or a Story caption. */
  const slideText = (k: Kind) => {
    switch (k) {
      case "cover": return tx.shCover;
      case "numbers": return fill(tx.shNumbers, { q: num(d.quizzes), c: num(d.correct) });
      case "calendar": return fill(tx.shCalendar, { n: num(d.active_days) });
      case "subjects": return d.subjects[0] ? fill(tx.shSubjects, { s: d.subjects[0].title }) : tx.shCover;
      case "rank": return showRank(d) ? fill(tx.shRank, { p: d.top_pct ?? 0 }) : fill(tx.shCreator, { n: num(d.created), r: num(d.reach) });
      case "family": return fill(tx.shFamily, { p: num(d.community?.players ?? 0) });
      default: return fill(tx.shareText, { q: num(d.quizzes), c: num(d.correct) });
    }
  };
  const openSheet = () => { haptic.select(); setSheet(true); };
  const closeSheet = () => { if (!making) setSheet(false); };
  const toChat = () => {
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(d.share_link)}&text=${encodeURIComponent(slideText(kind))}`);
    setSheet(false);
  };
  const toStory = async () => {
    setMaking(true);
    try {
      const { url } = await api.wrappedShare(kind, lang, demo);
      shareStory(url, `${slideText(kind)}\n@SimpleQuizzer_bot`, d.share_link);
      haptic.ok();
      setSheet(false);
    } catch {
      haptic.bad();
      toast(tx.shareErr, "bad");
    } finally {
      setMaking(false);
    }
  };
  const share = openSheet;
  const hold = paused || sheet;

  return (
    <div className={`wr wr-s-${kind}${hold ? " wr-paused" : ""}`} onPointerDown={down} onPointerUp={up} onPointerCancel={up} onPointerLeave={up}
      onContextMenu={(e) => e.preventDefault()}>
      <div className="wr-grain" aria-hidden="true" />
      {kind === "family" && <Snow />}
      <div className="wr-bars" aria-hidden="true">
        {slides.map((_, k) => (
          <span key={k} className="wr-bar">
            <i className={k < i ? "done" : k === i && !last ? "run" : k === i ? "done" : ""}
              style={k === i && !last ? { animationDuration: `${SLIDE_MS}ms`, animationPlayState: hold ? "paused" : "running" } : undefined}
              onAnimationEnd={k === i ? () => move(i + 1) : undefined} />
          </span>
        ))}
      </div>
      <div className="wr-brand" aria-hidden="true"><img src={`${import.meta.env.BASE_URL}brand/badge.png`} alt="" />SimpleQuizzer · 2026</div>
      {!last && <>
        <button className="wr-zone wr-zone-l" aria-label={tx.prev} onClick={() => tap(-1)} />
        <button className="wr-zone wr-zone-r" aria-label={tx.next} onClick={() => tap(1)} />
      </>}
      <div className={`wr-body ${dir > 0 ? "wr-fwd" : "wr-back"}`} key={i} aria-live="polite">
        {kind === "cover" && <Cover tx={tx} name={name} />}
        {kind === "numbers" && <Numbers d={d} tx={tx} />}
        {kind === "calendar" && <Calendar d={d} tx={tx} />}
        {kind === "subjects" && <Subjects d={d} tx={tx} />}
        {kind === "rank" && <Rank d={d} tx={tx} />}
        {kind === "family" && <Family d={d} tx={tx} lang={lang} />}
        {kind === "end" && <End d={d} tx={tx} name={name} onShare={share} onAgain={() => move(0)} />}
      </div>
      {!last && (
        <button className="wr-share" aria-label={tx.shareTitle} onPointerDown={stop} onPointerUp={stop} onClick={openSheet}>
          <Icon name="send" />
        </button>
      )}
      {sheet && (
        <div className="wr-sheet-bg" onPointerDown={stop} onPointerUp={stop} onClick={closeSheet}>
          <div className="wr-sheet" role="dialog" aria-label={tx.shareTitle} onClick={stop}>
            <span className="wr-sheet-grip" aria-hidden="true" />
            <b className="wr-sheet-t">{tx.shareTitle}</b>
            <p className="wr-sheet-q">{slideText(kind)}</p>
            {story && (
              <button className="wr-sheet-btn main" disabled={making} onClick={toStory}>
                {making ? <><Spinner /> {tx.making}</> : <>📲 {tx.toStory}</>}
              </button>
            )}
            <button className={`wr-sheet-btn ${story ? "" : "main"}`} disabled={making} onClick={toChat}>💬 {tx.toChat}</button>
            <button className="wr-sheet-btn ghost" disabled={making} onClick={closeSheet}>{tx.cancel}</button>
          </div>
        </div>
      )}
    </div>
  );
}

function Cover({ tx, name }: { tx: Txt; name: string }) {
  return (
    <div className="wr-cover">
      <div className="wr-year"><span className="wr-hollow">20</span><span className="wr-lime">26</span>
        <span className="wr-sticker">{tx.sticker}</span></div>
      <p className="wr-kicker">{tx.kicker}</p>
      <h1 className="wr-h1">{tx.title}</h1>
      <p className="wr-sub">{fill(tx.sub, { name: name || "🙂" })}</p>
      <span className="wr-pill wr-pill-r">{tx.tap} →</span>
    </div>
  );
}

function Ring({ pct }: { pct: number }) {
  const r = 52, c = 2 * Math.PI * r;
  return (
    <svg className="wr-ring" viewBox="0 0 128 128" aria-hidden="true">
      <circle cx="64" cy="64" r={r} className="wr-ring-track" />
      <circle cx="64" cy="64" r={r} className="wr-ring-val" strokeDasharray={c}
        style={{ "--wr-off": c * (1 - pct / 100), "--wr-c": c } as CSSProperties} />
    </svg>
  );
}

function Numbers({ d, tx }: { d: W; tx: Txt }) {
  const note = tx.acc[d.accuracy >= 90 ? 2 : d.accuracy >= 75 ? 1 : 0];
  return (
    <div className="wr-col">
      <p className="wr-kicker wr-white">{tx.thisYear}</p>
      <p className="wr-huge wr-lime"><Count to={d.quizzes} /></p>
      <p className="wr-h2">{tx.quizzes}</p>
      <div className="wr-acc">
        <div className="wr-ring-box"><Ring pct={d.accuracy} /><span className="wr-ring-num"><Count to={d.accuracy} />%</span></div>
        <div><p className="wr-h2">{tx.accuracy}</p><span className="wr-pill">{note}</span></div>
      </div>
      <div className="wr-tiles">
        <Tile v={<Count to={d.questions} />} label={tx.questions} />
        <Tile v={<Count to={d.correct} />} label={tx.correct} />
        <Tile v={timeParts(d.minutes, tx)[0]} label={timeParts(d.minutes, tx)[1]} />
      </div>
    </div>
  );
}

function Tile({ v, label }: { v: ReactNode; label: string }) {
  return <div className="wr-tile"><b>{v}</b><span>{label}</span></div>;
}

/** 12 small month calendars (Mon first); each day lights up in order. */
function Calendar({ d, tx }: { d: W; tx: Txt }) {
  const best = d.best_day ? Math.round((Date.parse(d.best_day + "T00:00:00Z") - Date.UTC(2026, 0, 1)) / 864e5) : -1;
  const step = reduced() ? 0 : 2600 / 365;
  let idx = 0;
  const bm = d.best_month ? tx.months[d.best_month - 1] : null;
  const bd = d.best_day ? new Date(d.best_day + "T00:00:00Z") : null;
  return (
    <div className="wr-col">
      <h2 className="wr-h1 wr-sm">{tx.calTitle}</h2>
      <div className="wr-months">
        {Array.from({ length: 12 }, (_, m) => {
          const days = new Date(Date.UTC(2026, m + 1, 0)).getUTCDate();
          const lead = (new Date(Date.UTC(2026, m, 1)).getUTCDay() + 6) % 7;
          const cells = [];
          for (let k = 0; k < lead; k++) cells.push(<i key={"e" + k} className="wr-day wr-day-x" />);
          for (let k = 0; k < days; k++, idx++) {
            const lvl = d.days[idx] ?? "0";
            cells.push(<i key={k} className={`wr-day l${lvl}${idx === best ? " wr-best" : ""}`}
              style={{ animationDelay: `${Math.round(idx * step)}ms` }} />);
          }
          return (
            <div key={m} className={`wr-month${d.best_month === m + 1 ? " on" : ""}`}>
              <span>{tx.short[m]}</span>
              <div className="wr-grid">{cells}</div>
            </div>
          );
        })}
      </div>
      <div className="wr-legend"><span>{tx.less}</span>{[0, 1, 2, 3, 4].map((l) => <i key={l} className={`wr-day l${l} lit`} />)}<span>{tx.more}</span></div>
      <div className="wr-facts">
        {bd && <div><span>{tx.bestDay}</span><b>{tx.day(bd.getUTCDate(), bd.getUTCMonth())}</b><em>{fill(tx.bestDayN, { n: d.best_day_n })}</em></div>}
        {bm && <div><span>{tx.bestMonth}</span><b>{bm}</b></div>}
        <div><span>{tx.activeDays}</span><b><Count to={d.active_days} ms={2600} /></b></div>
      </div>
    </div>
  );
}

function Subjects({ d, tx }: { d: W; tx: Txt }) {
  const top = Math.max(1, ...d.subjects.map((s) => s.n));
  return (
    <div className="wr-col">
      <h2 className="wr-h1 wr-sm">{tx.subjects}</h2>
      <ol className="wr-subs">
        {d.subjects.map((s, k) => (
          <li key={k} style={{ animationDelay: `${250 + k * 300}ms` }}>
            <span className="wr-n">{k + 1}</span>
            <div>
              <b>{s.title}</b>
              <span className="wr-track"><i style={{ "--w": `${Math.max(8, (s.n / top) * 100)}%`, animationDelay: `${450 + k * 300}ms` } as CSSProperties} /></span>
              <em>{fill(tx.times, { n: s.n })}</em>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Rank({ d, tx }: { d: W; tx: Txt }) {
  const ranked = showRank(d);
  const p = d.top_pct ?? 100;
  return (
    <div className="wr-col">
      {ranked && <>
        <p className="wr-kicker wr-white">{tx.rankTitle}</p>
        <div className="wr-rankrow">
          <p className="wr-huge wr-lime"><Count to={p} ms={900} />%</p>
          <div className="wr-dots" aria-hidden="true">
            {Array.from({ length: 100 }, (_, k) => <i key={k} className={k < p ? "on" : ""} style={{ animationDelay: `${k * 18}ms` }} />)}
          </div>
        </div>
        <p className="wr-h2">{fill(tx.rankLine, { p })}</p>
        <p className="wr-sub">{fill(tx.rankSub, { n: num(d.players) })}</p>
      </>}
      {d.created > 0 && (
        <div className="wr-glass">
          <span>{tx.creator}</span>
          <p><b className="wr-big"><Count to={d.created} ms={900} /></b> {tx.created}</p>
          {d.reach > 0 && <em>{fill(tx.reach, { r: num(d.reach) })}</em>}
        </div>
      )}
    </div>
  );
}

function Family({ d, tx, lang }: { d: W; tx: Txt; lang: Lang }) {
  const c = d.community!;
  const fmt = (n: number) => compact(n, tx, lang);
  // "Ulardan 148 tasi — sizniki", with the percent from 0.1% (smaller reads as nothing)
  const pct = c.quizzes > 0 ? (d.quizzes * 100) / c.quizzes : 0;
  const ps = pct >= 10 ? pct.toFixed(0) : pct.toFixed(1).replace(/\.0$/, "");
  const mine = d.quizzes > 0 && c.quizzes > 0
    ? fill(pct >= 0.1 ? tx.minePct : tx.mine, { q: num(d.quizzes), p: lang === "en" ? ps : ps.replace(".", ",") }) : null;
  return (
    <div className="wr-col">
      <span className="wr-pill wr-pill-coral">{tx.famKicker}</span>
      <h2 className="wr-h1 wr-sm">{tx.famTitle}</h2>
      <div className="wr-fam">
        <p><b className="wr-sun"><Count to={c.players} /></b><span>{tx.famPlayers}</span></p>
        <p><b><Count to={c.quizzes} ms={1800} fmt={fmt} /></b><span>{tx.famQuizzes}</span></p>
        {mine && <span className="wr-pill wr-pill-sun wr-mine">{mine}</span>}
        {c.questions > 0 && <p><b><Count to={c.questions} ms={2200} fmt={fmt} /></b><span>{tx.famQuestions}</span></p>}
      </div>
      <p className="wr-thanks">{tx.thanks}</p>
      <p className="wr-wish">{tx.wish} 🎄</p>
    </div>
  );
}

function Snow() {
  return (
    <div className="wr-snow" aria-hidden="true">{Array.from({ length: 36 }, (_, k) => <i key={k} style={{
      left: `${(k * 37) % 100}%`, animationDelay: `${-((k * 0.7) % 9)}s`, animationDuration: `${7 + (k % 5)}s`,
      width: 3 + (k % 4) * 2, height: 3 + (k % 4) * 2 }} />)}</div>
  );
}

function End({ d, tx, name, onShare, onAgain }: { d: W; tx: Txt; name: string; onShare: () => void; onAgain: () => void }) {
  const top = d.subjects[0]?.title;
  return (
    <div className="wr-col wr-end">
      <div className="wr-year wr-year-sm"><span className="wr-hollow">20</span><span className="wr-lime">26</span></div>
      <h2 className="wr-h1 wr-sm">{tx.endTitle}</h2>
      <p className="wr-sub">{name}</p>
      <div className="wr-tiles wr-tiles-2">
        <Tile v={num(d.quizzes)} label={tx.sQuizzes} />
        <Tile v={num(d.correct)} label={tx.sCorrect} />
        <Tile v={`${d.accuracy}%`} label={tx.accuracy} />
        <Tile v={num(d.active_days)} label={tx.sDays} />
      </div>
      {(top || showRank(d)) && (
        <div className="wr-endrow">
          {top && <div><span>{tx.sTop}</span><b>{top}</b></div>}
          {showRank(d) && <span className="wr-pill">{fill(tx.sRank, { p: d.top_pct ?? 0 })}</span>}
        </div>
      )}
      <div className="wr-actions">
        <button className="wr-btn" onClick={onShare}>📤 {tx.share}</button>
        <div className="wr-row2">
          <button className="wr-btn wr-btn-ghost" onClick={onAgain}>↺ {tx.again}</button>
          <button className="wr-btn wr-btn-ghost" onClick={() => (tg ? tg.close() : go({ name: "library" }, true))}>{tx.close}</button>
        </div>
        <p className="wr-hint">{tx.chatHint}</p>
      </div>
    </div>
  );
}
