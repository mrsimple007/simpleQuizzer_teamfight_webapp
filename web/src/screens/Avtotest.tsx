import { useEffect, useState } from "react";
import { api, ApiError, type Avtotest as Data } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { openTelegram } from "../tg";
import { Icon, Spinner, toast } from "../ui";

const BOT = "Simplequizzer_bot";

/** 🚗 Avtotest: 139 tickets as normal quizzes, a 20-question exam, uz/ru questions. */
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
    const left = data.tickets.filter((x) => x.status !== "passed");
    const pool = left.length ? left : data.tickets;
    go({ name: "quiz", id: pool[Math.floor(Math.random() * pool.length)].quiz_id });
  };

  const share = () => {
    const link = `https://t.me/${BOT}?start=avtotest`;
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(t("avtShareText"))}`);
  };

  const passed = data?.tickets.filter((x) => x.status === "passed").length || 0;

  return (
    <div className="screen">
      <main className="screen-body" style={{ paddingTop: 20 }}>
        <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
          <h1 className="h1">{t("avtotest")}</h1>
          <div className="tabs" role="tablist" aria-label={t("avtLang")}>
            {(["uz", "ru"] as const).map((l) => (
              <button key={l} role="tab" aria-selected={l === lang} onClick={() => go({ name: "avtotest", lang: l }, true)}>
                {l === "uz" ? "O'zbek" : "Русский"}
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
            <section className="card pad" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <span className="label">{t("avtSummary", { t: data.tickets.length, q: data.questions })}</span>
              <p className="dim" style={{ fontSize: 14 }}>
                {t("avtExamText", { n: data.exam_size, m: data.exam_max_mistakes })}
              </p>
              <button className="btn btn-primary btn-lg btn-block" disabled={busy || !data.tickets.length} onClick={exam}>
                {busy ? <Spinner /> : t("avtExam")}
              </button>
              <div style={{ display: "flex", gap: 8 }}>
                <button className="btn btn-secondary" style={{ flex: 1 }} onClick={random}><Icon name="shuffle" />{t("avtRandom")}</button>
                <button className="btn btn-secondary" style={{ flex: 1 }} onClick={() => go({ name: "mistakes" })}><Icon name="rotate" />{t("mistakes")}</button>
                <button className="btn btn-secondary" aria-label={t("share")} onClick={share}><Icon name="send" /></button>
              </div>
            </section>

            <section style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              <span className="label">{t("avtTickets")} · {t("avtPassed", { n: passed, t: data.tickets.length })}</span>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(48px, 1fr))", gap: 6 }}>
                {data.tickets.map((x) => (
                  <button key={x.ticket}
                    className={`chip ${x.status === "passed" ? "ok" : x.status === "failed" ? "bad" : ""}`}
                    style={{ height: 44 }}
                    aria-label={t("avtTicketN", { n: x.ticket })}
                    onClick={() => go({ name: "quiz", id: x.quiz_id })}>
                    {x.ticket}
                  </button>
                ))}
              </div>
              {!data.tickets.length && <p className="empty">{t("avtNotReady")}</p>}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
