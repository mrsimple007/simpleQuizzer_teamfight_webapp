// ⚔️ University duels (#/uniduel, #/uniduel/<id>): pick another university, the server gives
// the challenge to a random active student there; both answer the same 10 questions alone
// within 24 hours. Win +30 / draw +15 / loss +5 ball to each player's university.
// The answer comes from the server only after answering. Reuses the player's look (.pl-*,
// .opt, .explain) and the Kunlik duel's VS card (.kd*); its own bits are .ud-* in styles.css.
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type OtmRow, type UdItem, type UdOverview, type UdView } from "../api";
import { t, type TKey } from "../i18n";
import { go } from "../router";
import { haptic } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { reloadGame } from "../game";

const LETTERS = ["A", "B", "C", "D", "E", "F", "G", "H"];

export default function UniDuel({ id }: { id?: number }) {
  return id ? <Play id={id} /> : <Hub />;
}

function hoursLeft(iso: string): number {
  return Math.max(0, Math.ceil((new Date(iso).getTime() - Date.now()) / 3600000));
}

function Failed({ err, retry }: { err: string; retry: () => void }) {
  return (
    <div className="page">
      <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
        <span style={{ flex: 1 }} className="dim">{err}</span>
        <button className="btn btn-secondary" onClick={retry}>{t("retry")}</button>
      </div>
    </div>
  );
}

const loadErr = (e: ApiError) => (e.status === 404 ? t("gOtmOff") : e.status === 0 ? t("offline") : t("loadError"));

// ── the hub: rules, duels waiting for me, the university picker, history ──

function Hub() {
  const [ov, setOv] = useState<UdOverview | null>(null);
  const [board, setBoard] = useState<OtmRow[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState<number | null>(null);

  const load = () => {
    setErr(null);
    api.udOverview().then(setOv).catch((e: ApiError) => setErr(e.status === 503 ? t("udNotReady") : loadErr(e)));
    api.otm().then((o) => setBoard(o.board)).catch(() => setBoard([]));
  };
  useEffect(load, []);

  const unis = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (board || []).filter((u) => u.kind !== "Boshqa" && u.id !== ov?.my_uni?.id
      && (!s || u.short.toLowerCase().includes(s) || u.name.toLowerCase().includes(s)));
  }, [board, q, ov]);

  if (err) return <Failed err={err} retry={load} />;
  if (!ov) return <div className="page"><div className="empty"><Spinner /></div></div>;

  const left = Math.max(0, ov.limit - ov.sent_today);
  const waiting = ov.items.filter((x) => x.open && !x.my_done);
  const rest = ov.items.filter((x) => !(x.open && !x.my_done));
  const canPick = !!ov.my_uni && ov.my_uni.kind !== "Boshqa";

  const challenge = async (u: OtmRow) => {
    if (busy || !left) return;
    haptic.select();
    setBusy(u.id);
    try {
      const r = await api.udCreate(u.id);
      haptic.ok();
      toast(t("udSent", { name: r.rival, uni: r.rival_uni || u.short }), "ok");
      go({ name: "uniduel", id: r.id });
    } catch (e) {
      const err = e as ApiError;
      const key = ({ no_opponent: "udNoOpponent", limit: "udLimit", no_questions: "udNoQuestions",
        no_uni: "udNeedUni", not_uni: "udNotUni" } as Record<string, TKey>)[err.message];
      toast(key ? t(key, { uni: u.short }) : err.status === 0 ? t("offline") : t("loadError"), "bad");
      if (err.message === "limit") load();
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="page stagger">
      <section className="hero-tile coral wide ud-hero" style={{ cursor: "default" }}>
        <span style={{ display: "flex", flexDirection: "column", gap: 6, maxWidth: "68%", alignItems: "flex-start" }}>
          <span className="tag">{t("udTag")}</span>
          <span className="t">{t("udTitle")}</span>
          <span className="s">{t("udHint")}</span>
        </span>
        <span className="art" aria-hidden="true">⚔️</span>
      </section>

      <div className="ud-rules" aria-label={t("udRulesLabel")}>
        <span><b className="num">+30</b>{t("udWin")}</span>
        <span><b className="num">+15</b>{t("udDraw")}</span>
        <span><b className="num">+5</b>{t("udLose")}</span>
      </div>

      {waiting.length > 0 && (
        <section className="ud-list">
          <h2 className="h2">🔥 {t("udYourTurn")}</h2>
          {waiting.map((x) => <DuelRow key={x.id} x={x} />)}
        </section>
      )}

      {!ov.my_uni ? (
        <div className="card pad ud-need">
          <span>{t("udNeedUni")}</span>
          <button className="btn btn-primary" onClick={() => go({ name: "rating", tab: "otm", pick: true })}>🏛 {t("udPickMine")}</button>
        </div>
      ) : !canPick ? (
        <div className="card pad ud-need"><span>{t("udNotUni")}</span></div>
      ) : (
        <section className="ud-pick">
          <div className="ud-pick-head">
            <h2 className="h2">{t("udPickTitle", { uni: ov.my_uni.short })}</h2>
            <span className={`label num ${left ? "" : "bad"}`}>{t("udLeft", { n: left, max: ov.limit })}</span>
          </div>
          <label className="ud-search">
            <Icon name="search" size={18} />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("udSearch")} aria-label={t("udSearch")} />
          </label>
          {!board ? <div className="empty"><Spinner /></div> : !unis.length ? (
            <p className="label" style={{ textAlign: "center" }}>{t("udNoUnis")}</p>
          ) : (
            <div className="ud-unis">
              {unis.slice(0, 60).map((u) => (
                <button key={u.id} className="row-link ud-uni" disabled={!left || busy !== null} onClick={() => challenge(u)}>
                  <span className="ud-rank num">#{u.rank}</span>
                  <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
                    <b className="ellipsis">{u.short}</b>
                    <span className="label ellipsis">{u.name}</span>
                  </span>
                  {busy === u.id ? <Spinner /> : <span className="ud-go">⚔️</span>}
                </button>
              ))}
            </div>
          )}
          {!left && <p className="label" style={{ textAlign: "center" }}>{t("udLimit")}</p>}
        </section>
      )}

      <section className="ud-friends">
        <h2 className="h2">{t("udFriendsTitle")}</h2>
        <button className="row-link" onClick={() => go({ name: "daily" })}>
          <span className="badge honey"><span aria-hidden="true">🗓️</span></span>
          <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
            <b className="ellipsis">{t("udFriendKunlik")}</b>
            <span className="label ellipsis">{t("udFriendKunlikSub")}</span>
          </span>
          <Icon name="chevron" />
        </button>
        <button className="row-link" onClick={() => go({ name: "battle", duel: true })}>
          <span className="badge coral"><span aria-hidden="true">🥊</span></span>
          <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
            <b className="ellipsis">{t("udFriendQuiz")}</b>
            <span className="label ellipsis">{t("udFriendQuizSub")}</span>
          </span>
          <Icon name="chevron" />
        </button>
      </section>

      {rest.length > 0 && (
        <section className="ud-list">
          <h2 className="h2">{t("udHistory")}</h2>
          {rest.map((x) => <DuelRow key={x.id} x={x} />)}
        </section>
      )}
      <p className="label" style={{ textAlign: "center" }}>{t("udFair")}</p>
    </div>
  );
}

const RESULT_KEY: Record<string, TKey> = {
  won: "udResWon", lost: "udResLost", draw: "udResDraw", alone: "udResAlone", missed: "udResMissed", none: "udResNone",
};

function DuelRow({ x }: { x: UdItem }) {
  const status = x.result ? t(RESULT_KEY[x.result])
    : !x.my_done ? t("udPlayNow", { h: hoursLeft(x.expires_at) })
    : t("udWaiting");
  const cls = x.result === "won" ? "win" : x.result === "lost" || x.result === "missed" ? "loss" : x.result ? "" : !x.my_done ? "hot" : "";
  return (
    <button className={`row-link ud-row ${cls}`} onClick={() => go({ name: "uniduel", id: x.id })}>
      <span className="ud-vs-mini" aria-hidden="true">{x.side === "from" ? "⚔️" : "🛡️"}</span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
        <b className="ellipsis">{x.rival}{x.rival_uni ? ` · ${x.rival_uni}` : ""}</b>
        <span className="label ellipsis">{status}</span>
      </span>
      {x.result && x.result !== "none" && x.result !== "missed" ? (
        <span className="ud-score num">{x.my_right}{x.rival_right != null ? `:${x.rival_right}` : ""}</span>
      ) : null}
      {x.ball > 0 && <span className="dl-ball num">+{x.ball}</span>}
    </button>
  );
}

// ── one duel: play, then wait for the rival or see the result ──

function Play({ id }: { id: number }) {
  const [d, setD] = useState<UdView | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pos, setPos] = useState(0);
  const [busy, setBusy] = useState(false);
  const [review, setReview] = useState(false);
  const [closed, setClosed] = useState(false);       // the summary: done, settled or expired (set on load and on 🏁)

  const load = () => {
    setErr(null);
    api.udView(id).then((v) => {
      setD(v);
      setClosed(v.me.done || v.settled || new Date(v.expires_at).getTime() <= Date.now());
      const first = v.questions.findIndex((q) => !v.answers[String(q.idx)]);
      setPos(first < 0 ? 0 : first);
    }).catch((e: ApiError) => setErr(e.status === 404 ? t("udNotFound") : loadErr(e)));
  };
  useEffect(load, [id]);

  if (err) return <Failed err={err} retry={load} />;
  if (!d) return <div className="page"><div className="empty"><Spinner /></div></div>;

  const qs = d.questions;
  const answers = d.answers;
  const answeredN = qs.filter((q) => answers[String(q.idx)]).length;
  const right = qs.filter((q) => answers[String(q.idx)]?.correct).length;
  const expired = !d.settled && new Date(d.expires_at).getTime() <= Date.now();

  if (closed && !review) return <Summary d={d} right={right} onReview={() => { setReview(true); setPos(0); }} />;

  const q = qs[pos];
  const a = answers[String(q.idx)];

  const pick = async (choice: number) => {
    if (a || busy || expired || review) return;
    haptic.select();
    setBusy(true);
    try {
      const r = await api.udAnswer(id, q.idx, choice);
      (r.correct ? haptic.ok : haptic.bad)();
      setD((x) => x && ({
        ...x,
        answers: { ...x.answers, [String(q.idx)]: { choice, correct: r.correct, answer: r.answer, explanation: r.explanation } },
        me: { ...x.me, right: r.right, done: r.done, ball: r.ball ?? x.me.ball },
        ...(r.result ? { settled: true, result: r.result, rival: { ...x.rival, done: true, right: r.rival_right ?? null } } : {}),
      }));
      if (r.result) reloadGame();
    } catch (e) {
      const s = (e as ApiError).status;
      if (s === 409 || s === 404) load();
      else toast(s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  const next = () => {
    const after = qs.findIndex((x, i) => i > pos && !answers[String(x.idx)]);
    const any = qs.findIndex((x) => !answers[String(x.idx)]);
    if (review) setPos((p) => Math.min(p + 1, qs.length - 1));
    else if (after >= 0) setPos(after);
    else if (any >= 0) setPos(any);
    else window.scrollTo(0, 0);
  };
  const last = review ? pos === qs.length - 1 : answeredN === qs.length;

  return (
    <div className="screen player">
      <header className="pl-head">
        <button className="pl-btn" aria-label={t("close")} onClick={() => (review ? setReview(false) : go({ name: "uniduel" }, true))}><Icon name="x" /></button>
        <div className="pl-title">
          <span className="ellipsis">⚔️ {d.me.uni || "OTM"} vs {d.rival.uni || "OTM"}</span>
          <span className="pl-count num">{pos + 1}<i>/{qs.length}</i></span>
        </div>
        <span className="dl-right num" aria-label={t("correctV")}>✓ {right}</span>
      </header>

      <div className="pl-progress">
        <div className="bar"><i style={{ width: (answeredN / qs.length) * 100 + "%" }} /></div>
      </div>

      <nav className="pl-strip" aria-label={t("udTitle")}>
        {qs.map((x, i) => {
          const s = answers[String(x.idx)];
          const cls = i === pos ? "cur" : !s ? "" : s.correct ? "ok" : "bad";
          return (
            <button key={x.idx} className={`chip ${cls}`} aria-current={i === pos ? "step" : undefined}
              aria-label={t("question", { n: i + 1 })} onClick={() => setPos(i)}>{i + 1}</button>
          );
        })}
      </nav>

      <main className="screen-body" style={{ paddingTop: 12 }}>
        {pos === 0 && !a && !review && (
          <p className="ud-intro">{t("udIntro", { name: d.rival.name, uni: d.rival.uni || "OTM", h: hoursLeft(d.expires_at) })}</p>
        )}
        <section className="pl-card" key={pos}>
          <span className="pl-badge">{t("question", { n: pos + 1 })}</span>
          <h2 className="q-text">{q.question}</h2>
        </section>

        <div role="radiogroup" className="pl-opts">
          {q.options.map((opt, i) => {
            let cls = "";
            if (a) cls = i === a.answer ? "ok" : i === a.choice ? "bad" : "fade";
            return (
              <button key={i} className={`opt ${cls}`} disabled={!!a || busy || expired || review} role="radio"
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
            </div>
            {a.explanation && <p className="ex-body">{a.explanation}</p>}
          </div>
        )}
      </main>

      <footer className="screen-foot pl-foot">
        <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={(!a && !review) || busy}
          onClick={() => (last ? (review ? setReview(false) : (setClosed(true), window.scrollTo(0, 0))) : next())}>
          {last ? <>🏁 {t("finish")}</> : <>{t("nextQuestion")}<Icon name="chevron" size={18} /></>}
        </button>
      </footer>
    </div>
  );
}

function Summary({ d, right, onReview }: { d: UdView; right: number; onReview: () => void }) {
  const total = d.questions.length;
  const res = d.result;
  const expired = !d.settled && new Date(d.expires_at).getTime() <= Date.now();
  const head = res === "won" ? "🏆" : res === "lost" ? "💪" : res === "draw" ? "🤝" : res === "alone" ? "⏰" : d.me.done ? "⏳" : "⌛";
  const title = res ? t(RESULT_KEY[res]) : d.me.done ? t("udWaitTitle") : expired ? t("udExpired") : t("udWaitTitle");
  const showVs = d.me.done || res === "won" || res === "lost" || res === "draw";
  const vs = res === "won" ? "won" : res === "lost" ? "lost" : res === "draw" ? "draw" : "none";
  return (
    <div className="page dl-sum stagger">
      <section className={`dl-sum-hero ${res === "won" ? "hi" : res === "lost" || res === "missed" ? "lo" : "mid"}`}>
        <span className="e" aria-hidden="true">{head}</span>
        <h1>{title}</h1>
        {d.me.done && <div className="big num">{right}<span>/{total}</span></div>}
        {d.me.ball > 0 && <p className="ud-ball">{t("udBallTo", { n: d.me.ball, uni: d.me.uni || "OTM" })}</p>}
        {!d.settled && d.me.done && <p>{t("udWaitText", { name: d.rival.name, h: hoursLeft(d.expires_at) })}</p>}
      </section>
      {showVs && (
        <section className={`kd ${vs}`}>
          <header><span aria-hidden="true">⚔️</span><b>{t("udTitle")}</b></header>
          <div className="kd-vs">
            <div className={`kd-side me${res === "won" ? " win" : ""}`}>
              <span className="who">{t("kdYou")}</span>
              {d.me.uni && <span className="uni">{d.me.uni}</span>}
              <span className="sc num">{d.me.done ? right : "–"}<i>/{total}</i></span>
            </div>
            <span className="kd-mid" aria-hidden="true">VS</span>
            <div className={`kd-side${res === "lost" ? " win" : ""}`}>
              <span className="who">{d.rival.name}</span>
              {d.rival.uni && <span className="uni">{d.rival.uni}</span>}
              <span className="sc num">{d.rival.right != null ? d.rival.right : d.rival.done ? "✓" : "…"}<i>/{total}</i></span>
            </div>
          </div>
          {!d.settled && <p className="kd-res">{t(d.rival.done ? "udRivalDone" : "udRivalNotYet", { name: d.rival.name })}</p>}
        </section>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <button className="btn btn-primary btn-lg btn-block" onClick={() => go({ name: "uniduel" }, true)}>⚔️ {t("udAnother")}</button>
        {d.me.done && <button className="btn btn-secondary btn-lg btn-block" onClick={onReview}>{t("gDailyReview")}</button>}
        <button className="btn btn-secondary btn-lg btn-block" onClick={() => go({ name: "rating", tab: "otm" }, true)}>🏛 {t("gOtmTitle")}</button>
      </div>
    </div>
  );
}
