import { useEffect, useState } from "react";
import { api, type Me, type PartPosition } from "../api";
import { startDuel } from "../duel";
import { placeLabel } from "../topics";
import { t, duration } from "../i18n";
import { go } from "../router";
import { getLastResult } from "../store";
import { confirmDialog, shareQuiz, shareToGroup } from "../tg";
import { Icon, toast } from "../ui";
import { AttScore } from "./Attestation";

// Up to this many questions the answer map shows numbered chips; above it, small squares.
const NUMBERED_MAX = 60;

export default function Result({ me }: { me: Me }) {
  const r = getLastResult();
  const [pos, setPos] = useState<PartPosition | null>(null);   // 📚 this test is a part of a collection
  useEffect(() => {
    if (!r) go({ name: "library" }, true);
  }, [r]);
  useEffect(() => {
    if (r?.mode === "quiz" && r.quizId) api.partOf(r.quizId).then((x) => setPos(x.collection)).catch(() => {});
  }, [r?.quizId]);
  if (!r) return null;

  const pct = r.total ? Math.round((r.correct / r.total) * 100) : 0;
  const tier = pct >= 85 ? "hi" : pct >= 60 ? "mid" : "lo";
  const stars = pct >= 90 ? 3 : pct >= 70 ? 2 : pct >= 40 ? 1 : 0;
  const emoji = pct === 100 ? "🏆" : tier === "hi" ? "🎉" : tier === "mid" ? "👍" : "💪";
  const msg = pct === 100 ? t("resPerfect") : tier === "hi" ? t("resGreat") : tier === "mid" ? t("resGood") : t("resLow");
  const perQ = r.total ? Math.round(r.seconds / r.total) : 0;
  const numbered = r.cells.length <= NUMBERED_MAX;
  const cols = r.cells.length > 120 ? 14 : r.cells.length > 40 ? 10 : 8;

  const restart = async () => {
    if (!r.quizId || !(await confirmDialog(t("restartConfirm")))) return;
    try {
      await api.reset(r.quizId, false);
      go({ name: "quiz", id: r.quizId }, true);
    } catch {
      toast(t("loadError"), "bad");
    }
  };

  const share = () => r.quizId && shareQuiz(r.quizId, r.title);
  const toGroup = () => r.quizId && shareToGroup(r.quizId);
  const duel = () => r.quizId && startDuel(r.quizId, me, { title: r.title, correct: r.correct, total: r.total });

  return (
    <div className="screen">
      <header className="pl-head">
        <span style={{ width: 44, flexShrink: 0 }} aria-hidden="true" />
        <div className="pl-title">
          <span className="ellipsis">{r.title}</span>
          <span className="res-kind">{r.mode === "review" ? t("reviewDone") : t("testDone")}</span>
        </div>
        <button className="pl-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
      </header>

      <main className="screen-body" style={{ gap: 16, paddingTop: 10 }}>
        {r.att ? <AttScore a={r.att} /> : <section className={`res-hero ${tier}`}>
          {tier === "hi" && <Sparkles />}
          <div className="res-ring" style={{ ["--p" as string]: pct }} role="img" aria-label={`${pct}%`}>
            <div>
              <b>{pct}<i>%</i></b>
              <span>{r.correct} / {r.total} {t("rightShort")}</span>
            </div>
          </div>
          <div className="res-stars" aria-label={`${stars} / 3`}>
            {[0, 1, 2].map((i) => <span key={i} className={i < stars ? "on" : ""} style={{ animationDelay: `${520 + i * 140}ms` }}>★</span>)}
          </div>
          <h1 className="res-msg"><span aria-hidden="true">{emoji}</span> {msg}</h1>
        </section>}

        <div className="res-stats">
          <Stat tone="ok" icon="✓" label={t("right")} value={String(r.correct)} />
          <Stat tone="bad" icon="✕" label={t("wrong")} value={String(r.wrong)} />
          <Stat tone="skip" icon="»" label={t("skipped")} value={String(r.skipped)} />
          <Stat tone="time" icon="⏱" label={t("time")} value={duration(r.seconds)} sub={r.total ? t("resPerQ", { s: perQ }) : undefined} />
        </div>

        <section className="res-map" aria-label={t("resMap")}>
          <div className="res-map-head">
            <span className="res-map-title">{t("resMap")}</span>
            <span className="res-legend">
              <i className="ok" />{r.correct}
              <i className="bad" />{r.wrong}
              {r.skipped > 0 && <><i className="skip" />{r.skipped}</>}
            </span>
          </div>
          {numbered ? (
            <div className="res-chips">
              {r.cells.map((c, i) => <span key={i} className={`chip sm ${c === "ok" ? "ok" : c === "bad" ? "bad" : ""}`}>{i + 1}</span>)}
            </div>
          ) : (
            <div className="res-dots" style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
              {r.cells.map((c, i) => <span key={i} title={String(i + 1)} className={c} />)}
            </div>
          )}
        </section>
      </main>

      <footer className="screen-foot pl-foot" style={{ flexDirection: "column" }}>
        {r.att && (
          <div className="att-res-actions">
            <button className="btn btn-primary btn-lg" onClick={() => go({ name: "att", s: r.att!.subject, c: r.att!.category || undefined }, true)}>
              <Icon name="rotate" /> {t("attNew")}
            </button>
            <button className="btn btn-secondary btn-lg" onClick={() => { go({ name: "att" }, true); setTimeout(() => document.getElementById("att-my")?.scrollIntoView(), 600); }}>
              {t("attResults")}
            </button>
          </div>
        )}
        {r.wrong > 0 && (
          <button className={`btn ${r.att ? "btn-secondary" : "btn-primary btn-lg"} btn-block`} onClick={() => go({ name: "mistakes", quizId: r.quizId }, true)}>
            <span aria-hidden="true">🧠</span> {t("reviewMistakesN", { n: r.wrong })}
          </button>
        )}
        {pos && (
          <div className="col-next-row">
            {pos.next ? (
              <button className="col-next press" onClick={() => go({ name: "quiz", id: pos.next! }, true)}>
                <span className="e" aria-hidden="true">📚</span>
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
                  <b className="ellipsis">{pos.next_place ? t("colNextX", { x: placeLabel(pos.next_place) }) : t("colNextPart", { n: pos.n + 1 })}</b>
                  <span className="ellipsis">{t("colOfParts", { n: pos.n, total: pos.parts })} · {pos.title}</span>
                </span>
                <Icon name="chevron" />
              </button>
            ) : (
              <button className="col-next press" onClick={() => go({ name: "col", id: pos.id }, true)}>
                <span className="e" aria-hidden="true">🎉</span>
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
                  <b>{t("colLastDone")}</b>
                  <span className="ellipsis">{pos.title}</span>
                </span>
                <Icon name="chevron" />
              </button>
            )}
            {pos.next && (
              <button className="col-all press" aria-label={t("colAllParts")} onClick={() => go({ name: "col", id: pos.id }, true)}>
                <Icon name="book" />
              </button>
            )}
          </div>
        )}
        {r.mode === "quiz" && r.quizId && !r.att && (
          <button className="duel-cta press" onClick={duel}>
            <span className="e" aria-hidden="true">⚔️</span>
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
              <b>{t("duelCta")}</b>
              <span className="ellipsis">{t("duelCtaSub", { a: r.correct, b: r.total })}</span>
            </span>
            <Icon name="send" />
          </button>
        )}
        {r.mode === "quiz" ? (
          <div className="res-actions">
            <button className="res-act" onClick={restart}><span className="i blue"><Icon name="rotate" /></span>{t("restart")}</button>
            <button className="res-act" onClick={share}><span className="i green"><Icon name="send" /></span>{t("share")}</button>
            <button className="res-act" onClick={toGroup}><span className="i purple"><Icon name="users" /></span>{t("shareGroup")}</button>
          </div>
        ) : (
          <button className={`btn ${r.wrong > 0 ? "btn-secondary" : "btn-primary btn-lg"} btn-block`} onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>
        )}
      </footer>
    </div>
  );
}

function Stat({ tone, icon, label, value, sub }: { tone: string; icon: string; label: string; value: string; sub?: string }) {
  return (
    <div className={`res-stat ${tone}`}>
      <span className="ic" aria-hidden="true">{icon}</span>
      <div style={{ minWidth: 0 }}>
        <b className="v">{value}</b>
        <span className="l">{label}</span>
        {sub && <span className="s">{sub}</span>}
      </div>
    </div>
  );
}

function Sparkles() {
  const spots = [
    { l: "12%", t: "16%", d: 0, s: 18 }, { l: "84%", t: "12%", d: 300, s: 22 }, { l: "8%", t: "58%", d: 600, s: 14 },
    { l: "90%", t: "52%", d: 150, s: 16 }, { l: "22%", t: "84%", d: 450, s: 12 }, { l: "78%", t: "82%", d: 750, s: 14 },
  ];
  return (
    <div className="res-sparks" aria-hidden="true">
      {spots.map((p, i) => <span key={i} style={{ left: p.l, top: p.t, fontSize: p.s, animationDelay: `${p.d}ms` }}>✦</span>)}
    </div>
  );
}
