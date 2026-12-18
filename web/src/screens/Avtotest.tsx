import { useEffect, useState } from "react";
import { api, ApiError, type Avtotest as Data } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, haptic, openTelegram } from "../tg";
import { Icon, Spinner, toast } from "../ui";

/** 🚗 Avtotest: 139 tickets as normal quizzes, a 20-question exam, uz/ru questions.
 *  Look: a night road. The page's gold accent is the lane marking; progress is the road
 *  already driven. Styles: .avt-* in styles.css. */
export default function Avtotest({ lang }: { lang: "uz" | "ru" }) {
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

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
  const pct = total ? Math.round((passed / total) * 100) : 0;

  return (
    <div className="screen">
      <main className="screen-body avt" style={{ paddingTop: 20 }}>
        <header className="avt-head">
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <span className="label">{t("avtEntry")}</span>
            <h1 className="h1">{t("avtotest")}</h1>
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
                <div>
                  <div className="avt-big num">{passed}<span>/{total}</span></div>
                  <div className="label">{t("avtPassedLabel")}</div>
                </div>
                <div className="avt-stats">
                  <span><i className="ok" />{passed}</span>
                  <span><i className="bad" />{failed}</span>
                  <span className="num muted">{pct}%</span>
                </div>
              </div>
              <div className="avt-lane" aria-hidden="true">
                <div className="avt-lane-fill" style={{ width: `${Math.max(pct, 2)}%` }} />
              </div>
              <p className="avt-rule">{t("avtExamText", { n: data.exam_size, m: data.exam_max_mistakes })}</p>
              <button className="btn btn-primary btn-lg btn-block" disabled={busy || !total} onClick={exam}>
                {busy ? <Spinner /> : <>{t("avtExam")}<Icon name="chevron" size={16} /></>}
              </button>
            </section>

            <div className="avt-actions">
              <button onClick={random}><Icon name="shuffle" /><span>{t("avtRandom")}</span></button>
              <button onClick={() => go({ name: "mistakes" })}><Icon name="rotate" /><span>{t("mistakes")}</span></button>
              <button onClick={share}><Icon name="send" /><span>{t("share")}</span></button>
            </div>

            <section style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                <span style={{ fontWeight: 500 }}>{t("avtTickets")}</span>
                <span className="label">{t("avtSummary", { t: total, q: data.questions })}</span>
              </div>
              <div className="avt-grid">
                {data.tickets.map((x, i) => (
                  <button key={x.ticket}
                    className={`avt-tile ${x.status || ""}`}
                    style={{ animationDelay: `${Math.min(i, 40) * 8}ms` }}
                    aria-label={`${t("avtTicketN", { n: x.ticket })}${x.status === "passed" ? " ✓" : x.status === "failed" ? " ✗" : ""}`}
                    onClick={() => go({ name: "quiz", id: x.quiz_id })}>
                    <span className="num">{x.ticket}</span>
                  </button>
                ))}
              </div>
              {!total && <p className="empty">{t("avtNotReady")}</p>}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
