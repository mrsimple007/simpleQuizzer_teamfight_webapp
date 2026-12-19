import { useEffect, useState } from "react";
import { api, ApiError, type Avtotest as Data } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, haptic, openTelegram } from "../tg";
import { Icon, Spinner, toast } from "../ui";

/** 🚗 Avtotest: 139 tickets as normal quizzes, a 20-question exam, uz/ru questions.
 *  Readiness ring and a road the car drives along as tickets are passed, a separate exam
 *  card, ticket filters. Styles: .avt-* in styles.css. */
export default function Avtotest({ lang }: { lang: "uz" | "ru" }) {
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<"all" | "todo" | "failed" | "passed">("all");

  const load = () => {
    setErr(null);
    setData(null);
    api.avtotest(lang)
      .then(setData)
      .catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, [lang]);

  const exam = async () => {
    haptic.select();
    setBusy(true);
    try {
      const r = await api.avtotestExam(lang);
      go({ name: "quiz", id: r.quiz_id });
    } catch {
      toast(t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  const random = () => {
    if (!data?.tickets.length) return;
    haptic.select();
    const left = data.tickets.filter((x) => x.status !== "passed");
    const pool = left.length ? left : data.tickets;
    go({ name: "quiz", id: pool[Math.floor(Math.random() * pool.length)].quiz_id });
  };

  const share = () => {
    const link = `https://t.me/${BOT_USERNAME}?start=avtotest`;
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(t("avtShareText"))}`);
  };

  const total = data?.tickets.length || 0;
  const passed = data?.tickets.filter((x) => x.status === "passed").length || 0;
  const failed = data?.tickets.filter((x) => x.status === "failed").length || 0;
  const left = total - passed - failed;
  const pct = total ? Math.round((passed / total) * 100) : 0;
  const minutes = data ? Math.round((data.exam_size * data.seconds) / 60) : 0;
  const shown = (data?.tickets || []).filter((x) =>
    filter === "all" ? true : filter === "todo" ? !x.status : x.status === filter);

  return (
    <div className="page avt stagger">
      <header className="avt-head">
        <span className="avt-sign" aria-hidden="true">🚦</span>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
          <h1 className="h1">{t("avtotest")}</h1>
          <span className="label">{t("avtEntry")}</span>
        </div>
        <div className="avt-seg" role="tablist" aria-label={t("avtLang")}>
          {(["uz", "ru"] as const).map((l) => (
            <button key={l} role="tab" aria-selected={l === lang}
              onClick={() => l !== lang && go({ name: "avtotest", lang: l }, true)}>
              {l === "uz" ? "UZ" : "RU"}
            </button>
          ))}
        </div>
      </header>

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!data && !err && <div className="empty"><Spinner /></div>}

      {data && (
        <>
          <section className="avt-road" aria-label={t("avtPassed", { n: passed, t: total })}>
            <div className="avt-road-top">
              <Ring pct={pct} />
              <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
                <div className="avt-big num">{passed}<span>/{total}</span></div>
                <span className="avt-sub">{t("avtPassedLabel")}</span>
                <div className="avt-stats">
                  <span className="ok">✓ {passed}</span>
                  <span className="bad">✗ {failed}</span>
                  <span>{t("avtLeftN", { n: left })}</span>
                </div>
              </div>
            </div>
            <div className="avt-lane" aria-hidden="true">
              <div className="avt-lane-fill" style={{ width: `${Math.max(pct, 3)}%` }} />
              <span className="avt-car" style={{ left: `calc(${Math.max(pct, 3)}% - 22px)` }}>🚗</span>
              <span className="avt-flag">🏁</span>
            </div>
            {passed < total && <span className="avt-sub">{t("avtReadyHint")}</span>}
          </section>

          <section className="avt-exam">
            <div style={{ display: "flex", flexDirection: "column", gap: 4, maxWidth: "74%" }}>
              <span className="t">{t("avtExamTitle")}</span>
              <span className="s">{t("avtExamSub")}</span>
            </div>
            <span className="art" aria-hidden="true">📝</span>
            <div className="avt-chips">
              <span>❓ {t("avtQuestionsN", { n: data.exam_size })}</span>
              <span>⚠️ {t("avtMaxMistakesN", { n: data.exam_max_mistakes })}</span>
              <span>⏱ {t("avtMinutesN", { n: minutes })}</span>
            </div>
            <button className="btn btn-lg btn-block avt-go" disabled={busy || !total} onClick={exam}>
              {busy ? <Spinner /> : <>{t("avtExam")}<Icon name="chevron" size={18} /></>}
            </button>
          </section>

          <div className="avt-actions">
            <button className="purple" onClick={random}><span className="circle"><Icon name="shuffle" /></span><span>{t("avtRandom")}</span></button>
            <button className="coral" onClick={() => go({ name: "mistakes" })}><span className="circle"><Icon name="rotate" /></span><span>{t("mistakes")}</span></button>
            <button className="blue" onClick={share}><span className="circle"><Icon name="send" /></span><span>{t("share")}</span></button>
          </div>

          <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div className="section-title">
              <h2>{t("avtTickets")}</h2>
              <span className="label">{t("avtSummary", { t: total, q: data.questions })}</span>
            </div>
            <div className="avt-filters" role="tablist">
              {([["all", t("fAll"), total], ["todo", t("fTodo"), left], ["failed", t("fFailed"), failed], ["passed", t("fPassed"), passed]] as const).map(([id, label, n]) => (
                <button key={id} role="tab" aria-selected={filter === id} className={id} onClick={() => { haptic.select(); setFilter(id); }}>
                  {label}<span className="num">{n}</span>
                </button>
              ))}
            </div>
            <div className="avt-grid">
              {shown.map((x, i) => (
                <button key={x.ticket}
                  className={`avt-tile ${x.status || ""}`}
                  style={{ animationDelay: `${Math.min(i, 40) * 8}ms` }}
                  aria-label={`${t("avtTicketN", { n: x.ticket })}${x.status === "passed" ? " ✓" : x.status === "failed" ? " ✗" : ""}`}
                  onClick={() => go({ name: "quiz", id: x.quiz_id })}>
                  <span className="num">{x.ticket}</span>
                  {x.status && <i aria-hidden="true">{x.status === "passed" ? "✓" : "✗"}</i>}
                </button>
              ))}
            </div>
            {!total && <p className="empty">{t("avtNotReady")}</p>}
            {total > 0 && !shown.length && <p className="empty">{t("avtEmptyFilter")}</p>}
          </section>
        </>
      )}
    </div>
  );
}

/** Readiness ring: passed tickets out of all. */
function Ring({ pct }: { pct: number }) {
  const r = 34, c = 2 * Math.PI * r;
  return (
    <div className="avt-ring">
      <svg viewBox="0 0 84 84" aria-hidden="true">
        <circle cx="42" cy="42" r={r} className="track" />
        <circle cx="42" cy="42" r={r} className="fill" strokeDasharray={c} strokeDashoffset={c * (1 - pct / 100)} />
      </svg>
      <span className="v num">{pct}%</span>
      <span className="k">{t("avtReady")}</span>
    </div>
  );
}
