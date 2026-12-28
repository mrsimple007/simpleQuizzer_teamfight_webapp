// 🗓️ Phase 2: "Kunlik 10", the same questions for everyone today. The answer comes from
// the server only after the user answers; 10 ball per right answer and +20 for finishing
// go to the user's university. A question 3 people report as wrong stops counting.
// Reuses the player's look (.pl-*, .opt, .explain); its own bits are .dl-* in styles.css.
import { useEffect, useState } from "react";
import { api, ApiError, type Daily as Data, type DailyPast, type DailyRival } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, confirmDialog, haptic, openTelegram, shareKunlikCard } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { BallMeter, reloadGame, useGame } from "../game";
import { OtmInvite } from "./Otm";

const LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"];

export default function Daily() {
  const g = useGame();
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [answers, setAnswers] = useState<Record<number, DailyPast & { ball?: number }>>({});
  const [reported, setReported] = useState<number[]>([]);
  const [pos, setPos] = useState(0);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const load = () => {
    setErr(null);
    api.daily().then((d) => {
      const a: Record<number, DailyPast> = {};
      Object.entries(d.answers).forEach(([k, v]) => { a[Number(k)] = v; });
      setData(d);
      setAnswers(a);
      setReported(d.reported);
      const first = d.questions.findIndex((q) => !a[q.idx]);
      setPos(first < 0 ? 0 : first);
      setDone(d.questions.length > 0 && first < 0);
    }).catch((e: ApiError) =>
      setErr(e.status === 404 ? t("gOtmOff") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);

  if (err || !data) {
    return (
      <div className="page">
        {err ? (
          <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span style={{ flex: 1 }} className="dim">{err}</span>
            <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
          </div>
        ) : <div className="empty"><Spinner /></div>}
      </div>
    );
  }
  if (!data.questions.length) {
    return (
      <div className="page">
        <div className="empty" style={{ minHeight: "60vh", justifyContent: "center" }}>
          <span style={{ fontSize: 56 }} aria-hidden="true">🗓️</span>
          <p className="h2">{t("gDailyNone")}</p>
          <button className="btn btn-secondary" onClick={() => go({ name: "library" }, true)}>{t("gHome")}</button>
        </div>
      </div>
    );
  }

  const qs = data.questions;
  const right = qs.filter((q) => answers[q.idx]?.correct).length;
  const answeredN = qs.filter((q) => answers[q.idx]).length;

  if (done) {
    const pct = right / qs.length;
    return (
      <div className="page dl-sum stagger">
        <section className={`dl-sum-hero ${pct >= 0.7 ? "hi" : pct >= 0.4 ? "mid" : "lo"}`}>
          <span className="e" aria-hidden="true">{pct >= 0.7 ? "🏆" : pct >= 0.4 ? "💪" : "🌱"}</span>
          <h1>{t("gDailyDone")}</h1>
          <div className="big num">{right}<span>/{qs.length}</span></div>
          <div className="dl-dots" aria-hidden="true">
            {qs.map((q) => <span key={q.idx} className={answers[q.idx]?.correct ? "ok" : "bad"} />)}
          </div>
          <p>{t("gDailyTomorrow")}</p>
        </section>
        <Rival right={right} total={qs.length} />
        {g && g.ball_cap != null && <BallMeter today={g.ball_today || 0} cap={g.ball_cap} />}
        <OtmInvite />
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <button className="btn btn-primary btn-lg btn-block" onClick={() => go({ name: "rating", tab: "otm" }, true)}>🏛 {t("gOtmTitle")}</button>
          <button className="btn btn-secondary btn-lg btn-block" onClick={() => { setDone(false); setPos(0); }}>{t("gDailyReview")}</button>
          <button className="btn btn-secondary btn-lg btn-block" onClick={() => go({ name: "library" }, true)}>{t("gHome")}</button>
        </div>
      </div>
    );
  }

  const q = qs[pos];
  const a = answers[q.idx];

  const pick = async (choice: number) => {
    if (a || busy) return;
    haptic.select();
    setBusy(true);
    try {
      const r = await api.dailyAnswer(data.lang, q.idx, choice);
      (r.correct ? haptic.ok : haptic.bad)();
      setAnswers((m) => ({ ...m, [q.idx]: { choice, correct: r.correct, counted: r.counted, answer: r.answer, explanation: r.explanation, ball: r.ball_added } }));
      if (r.answered >= r.total) reloadGame();
    } catch (e) {
      const s = (e as ApiError).status;
      if (s === 409) load();                   // answered in another window, or the set changed
      else toast(s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  const report = async () => {
    if (!(await confirmDialog(t("gDailyReportAsk")))) return;
    try {
      await api.dailyReport(data.lang, q.idx);
      setReported((r) => [...r, q.idx]);
      toast(t("gDailyReported"), "ok");
    } catch {
      toast(t("loadError"), "bad");
    }
  };

  const next = () => {
    const after = qs.findIndex((x, i) => i > pos && !answers[x.idx]);
    const any = qs.findIndex((x) => !answers[x.idx]);
    if (after >= 0) setPos(after);
    else if (any >= 0) setPos(any);
    else { setDone(true); window.scrollTo(0, 0); }
  };

  return (
    <div className="screen player">
      <header className="pl-head">
        <button className="pl-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
        <div className="pl-title">
          <span className="ellipsis">🗓️ {t("gDaily")}</span>
          <span className="pl-count num">{pos + 1}<i>/{qs.length}</i></span>
        </div>
        <span className="dl-right num" aria-label={t("correctV")}>✓ {right}</span>
      </header>

      <div className="pl-progress">
        <div className="bar"><i style={{ width: (answeredN / qs.length) * 100 + "%" }} /></div>
      </div>

      <nav className="pl-strip" aria-label={t("gDaily")}>
        {qs.map((x, i) => {
          const s = answers[x.idx];
          const cls = i === pos ? "cur" : !s ? "" : s.correct ? "ok" : "bad";
          return (
            <button key={x.idx} className={`chip ${cls}`} aria-current={i === pos ? "step" : undefined}
              aria-label={t("question", { n: i + 1 })} onClick={() => setPos(i)}>{i + 1}</button>
          );
        })}
      </nav>

      <main className="screen-body" style={{ paddingTop: 12 }}>
        <section className="pl-card" key={pos}>
          <span className="pl-badge">{t("question", { n: pos + 1 })}</span>
          <h2 className="q-text">{q.question}</h2>
        </section>

        <div role="radiogroup" className="pl-opts">
          {q.options.map((opt, i) => {
            let cls = "";
            if (a) cls = i === a.answer ? "ok" : i === a.choice ? "bad" : "fade";
            return (
              <button key={i} className={`opt ${cls}`} disabled={!!a || busy} role="radio"
                aria-checked={a ? a.choice === i : false} onClick={() => pick(i)}>
                <span className="key">{LETTERS[i]}</span>
                <span className="txt">{opt}</span>
                {cls === "ok" && <span className="mark" aria-hidden="true">✓</span>}
                {cls === "bad" && <span className="mark" aria-hidden="true">✗</span>}
              </button>
            );
          })}
        </div>

        {a && (
          <div className={`explain ${a.correct ? "" : "bad"}`}>
            <div className="ex-head">
              <span className="ex-emoji" aria-hidden="true">{a.correct ? "🎉" : "💡"}</span>
              <span style={{ flex: 1 }}>{a.correct ? t("correctV") : t("wrongV", { x: LETTERS[a.answer] })}</span>
              {!!a.ball && <span className="dl-ball num">+{a.ball} {t("gBall")}</span>}
            </div>
            {a.explanation && <p className="ex-body">{a.explanation}</p>}
            {!a.counted && <p className="ex-body dim">{t("gDailyNotCounted")}</p>}
          </div>
        )}

        {a && (
          reported.includes(q.idx)
            ? <p className="label" style={{ textAlign: "center" }}>✓ {t("gDailyReported")}</p>
            : <button className="dl-report" onClick={report}>⚠️ {t("gDailyReport")}</button>
        )}
      </main>

      <footer className="screen-foot pl-foot">
        <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={!a || busy} onClick={next}>
          {answeredN === qs.length ? <>🏁 {t("finish")}</> : <>{t("nextQuestion")}<Icon name="chevron" size={18} /></>}
        </button>
      </footer>
    </div>
  );
}

// ── ⚔️ Kunlik 10 duel: the same 10 questions for everyone, so any finished player is a rival ──

/** The bot's challenge card into a chat the player picks (inline kd_<right>_<total>); older
 *  clients: Telegram's share sheet with the t.me/<bot>?start=kd_<me> link. Every tap is counted. */
async function challenge(right: number, total: number) {
  haptic.select();
  try {
    const { start } = await api.dailyChallenge();
    if (shareKunlikCard(right, total)) return;
    const link = `https://t.me/${BOT_USERNAME}?start=${start}`;
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(t("kdShare", { right, total }))}`);
  } catch (e) {
    toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
  }
}

/** After finishing: me against the friend who challenged me, or a random player who finished today. */
function Rival({ right, total }: { right: number; total: number }) {
  const [r, setR] = useState<DailyRival | null | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const load = () => {
    setBusy(true);
    api.dailyRival().then((x) => setR(x.rival)).catch(() => setR(null)).finally(() => setBusy(false));
  };
  useEffect(load, []);
  const res = !r ? null : right > r.right ? "won" : right < r.right ? "lost" : "draw";
  return (
    <section className={`kd ${res || "none"}`}>
      <header>
        <span aria-hidden="true">⚔️</span>
        <b>{r ? t(r.kind === "friend" ? "kdFriend" : "kdRandom") : t("kdTitle")}</b>
      </header>
      {r === undefined ? <div className="kd-wait"><Spinner /></div> : r && (
        <>
          <div className="kd-vs">
            <div className={`kd-side me${res === "won" ? " win" : ""}`}>
              <span className="who">{t("kdYou")}</span>
              <span className="sc num">{right}<i>/{total}</i></span>
            </div>
            <span className="kd-mid" aria-hidden="true">VS</span>
            <div className={`kd-side${res === "lost" ? " win" : ""}`}>
              <span className="who">{r.name}</span>
              {r.uni && <span className="uni">{r.uni}</span>}
              <span className="sc num">{r.right}<i>/{r.total}</i></span>
            </div>
          </div>
          <p className="kd-res">{t(res === "won" ? "kdWon" : res === "lost" ? (r.kind === "friend" ? "kdLostFriend" : "kdLost") : "kdDraw", { name: r.name })}</p>
        </>
      )}
      {r === null && <p className="kd-res">{t("kdNobody")}</p>}
      <div className="kd-btns">
        <button className="btn btn-primary btn-block" onClick={() => challenge(right, total)}>⚔️ {t("kdChallenge")}</button>
        {r && r.kind === "random" && (
          <button className="btn btn-secondary btn-block" disabled={busy} onClick={() => { haptic.select(); load(); }}>🎲 {t("kdAnother")}</button>
        )}
      </div>
    </section>
  );
}
