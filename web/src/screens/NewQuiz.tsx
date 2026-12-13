import { useEffect, useRef, useState } from "react";
import { api, ApiError, uploadForQuiz, type CreateOptions } from "../api";
import { t, money } from "../i18n";
import { go } from "../router";
import { haptic, openTelegram, tg } from "../tg";
import { Icon, Spinner } from "../ui";

const QUIZ_BOT = "https://t.me/SimpleQuizzer_bot";
const LANGS: [string, string][] = [["uz", "O'zbek"], ["ru", "Русский"], ["en", "English"]];
const TIMES = [15, 30, 45, 60, 90, 120];
const POLL_MS = 2000;
const GIVE_UP_MS = 4 * 60 * 1000;

type Phase = "form" | "uploading" | "queued" | "processing" | "failed";

/** "Fayldan quiz" and "Mavzu bo'yicha quiz": the bot generates it (webapp_jobs), this screen
 *  uploads, then follows the job and opens the quiz when it is ready. */
export default function NewQuiz({ kind }: { kind: "file" | "topic" }) {
  const [opts, setOpts] = useState<CreateOptions | null>(null);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [topic, setTopic] = useState("");
  const [n, setN] = useState(10);
  const [lang, setLang] = useState("auto");
  const [time, setTime] = useState(30);
  const [phase, setPhase] = useState<Phase>("form");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<{ text: string; topUp?: boolean } | null>(null);
  const [slow, setSlow] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    api.createOptions()
      .then((o) => {
        setOpts(o);
        setN(o.counts.includes(o.default_questions) ? o.default_questions : 10);
        setTime(TIMES.includes(o.default_time) ? o.default_time : 30);
        // a short topic is too little text to detect a language: use the user's own
        if (kind === "topic") setLang(o.language);
      })
      .catch((e: ApiError) => setLoadErr(e.status === 409 ? t("startBotFirst") : e.status === 0 ? t("offline") : t("loadError")));
    return () => { alive.current = false; };
  }, []);

  const price = opts ? (n <= opts.price_small_max ? opts.price_small_uzs : opts.price_large_uzs) : 0;
  const short = !!opts && !opts.free_now && opts.balance_uzs < price;
  const ready = kind === "file" ? !!file : topic.trim().length >= 5;
  const busy = phase !== "form" && phase !== "failed";

  const pickFile = (f: File | undefined) => {
    setError(null);
    if (!f || !opts) return;
    const ext = f.name.includes(".") ? f.name.split(".").pop()!.toLowerCase() : "";
    if (!opts.exts.includes(ext)) return setError({ text: t("errType") });
    if (f.size > opts.max_upload_mb * 1024 * 1024) return setError({ text: t("errTooLarge", { mb: opts.max_upload_mb }) });
    setFile(f);
  };

  const failText = (code: string | null) =>
    code === "insufficient_balance" ? { text: t("errInsufficient", { p: money(price) }), topUp: true }
    : code === "no_text" ? { text: t("errNoText") }
    : code === "too_short" ? { text: t("errTooShort") }
    : { text: t("errGeneration") };

  const follow = async (jobId: string) => {
    const started = Date.now();
    while (alive.current) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      if (!alive.current) return;
      if (Date.now() - started > GIVE_UP_MS) { setSlow(true); return; }
      try {
        const job = await api.job(jobId);
        if (job.status === "done" && job.quiz_id) {
          haptic.ok();
          go({ name: "quiz", id: job.quiz_id }, true);
          return;
        }
        if (job.status === "failed") {
          haptic.bad();
          setError(failText(job.error));
          setPhase("failed");
          return;
        }
        setPhase(job.status === "processing" ? "processing" : "queued");
      } catch {
        /* a missed poll is fine: try again */
      }
    }
  };

  const submit = async () => {
    if (!opts || !ready || busy || short) return;
    setError(null);
    setSlow(false);
    haptic.select();
    try {
      let jobId: string;
      if (kind === "file" && file) {
        setPhase("uploading");
        setProgress(0);
        jobId = (await uploadForQuiz(file, { questions: n, lang, quiz_time: time }, setProgress)).job_id;
      } else {
        setPhase("queued");
        jobId = (await api.createTopic({ topic: topic.trim(), questions: n, lang, quiz_time: time })).job_id;
      }
      setPhase("queued");
      follow(jobId);
    } catch (e) {
      const err = e as ApiError;
      haptic.bad();
      setPhase("failed");
      setError(
        err.status === 402 ? { text: t("errInsufficient", { p: money(price) }), topUp: true }
        : err.status === 413 ? { text: t("errTooLarge", { mb: opts.max_upload_mb }) }
        : err.status === 415 ? { text: t("errType") }
        : err.status === 429 ? { text: t("errBusy") }
        : err.status === 409 ? { text: t("startBotFirst") }
        : err.status === 0 ? { text: t("offline") }
        : { text: t("errGeneration") });
    }
  };

  const topUp = () => {
    openTelegram(`${QUIZ_BOT}?start=topup`);
    if (tg?.initData) setTimeout(() => tg?.close(), 300);
  };

  const title = kind === "file" ? t("newFileTitle") : t("newTopicTitle");

  if (busy || slow) return <Progress kind={kind} phase={phase} progress={progress} slow={slow} title={title} />;

  return (
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 20px 8px 12px" }}>
        <button className="icon-btn" aria-label={t("create")} onClick={() => (history.length > 1 ? history.back() : go({ name: "create" }, true))}><Icon name="back" /></button>
        <h1 style={{ flex: 1, fontSize: 17, fontWeight: 500 }}>{title}</h1>
      </header>

      <main className="screen-body" style={{ gap: 24 }}>
        {loadErr && <div className="card pad dim">{loadErr}</div>}
        {!opts && !loadErr && <div className="empty"><Spinner /></div>}

        {opts && kind === "file" && (
          <section>
            <input ref={fileInput} type="file" hidden accept={opts.exts.map((x) => "." + x).join(",")}
              onChange={(e) => { pickFile(e.target.files?.[0]); e.target.value = ""; }} />
            {file ? (
              <div className="card" style={{ padding: 16, display: "flex", alignItems: "center", gap: 12 }}>
                <span className="dim"><Icon name="file" size={20} /></span>
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                  <span className="ellipsis" style={{ fontWeight: 500 }}>{file.name}</span>
                  <span className="label num">{file.size < 1024 * 1024 ? `${Math.max(1, Math.round(file.size / 1024))} KB` : `${(file.size / 1024 / 1024).toFixed(1)} MB`}</span>
                </span>
                <button className="btn btn-secondary" onClick={() => fileInput.current?.click()}>{t("changeFile")}</button>
              </div>
            ) : (
              <button className="dropzone" onClick={() => fileInput.current?.click()}>
                <span className="dim"><Icon name="upload" size={24} /></span>
                <span style={{ fontWeight: 500 }}>{t("pickFile")}</span>
                <span className="label">{t("fileHint", { mb: opts.max_upload_mb })}</span>
              </button>
            )}
          </section>
        )}

        {opts && kind === "topic" && (
          <label className="field">{t("topicLabel")}
            <textarea className="textarea" rows={3} maxLength={3000} value={topic} placeholder={t("topicPh")}
              onChange={(e) => setTopic(e.target.value)} style={{ minHeight: 96 }} />
            <span className="label">{t("topicHint")}</span>
          </label>
        )}

        {opts && (
          <>
            <div className="field">{t("questionsCount")}
              <div className="seg" role="radiogroup" aria-label={t("questionsCount")}>
                {opts.counts.map((c) => (
                  <button key={c} role="radio" aria-checked={n === c} onClick={() => { haptic.select(); setN(c); }}>{c}</button>
                ))}
              </div>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 }}>
              <label className="field">{t("quizLang")}
                <select className="input" value={lang} onChange={(e) => setLang(e.target.value)}>
                  <option value="auto">{t("langAuto")}</option>
                  {LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </label>
              <label className="field">{t("time")}
                <select className="input" value={time} onChange={(e) => setTime(Number(e.target.value))}>
                  {TIMES.map((s) => <option key={s} value={s}>{t("secondsShort", { n: s })}</option>)}
                </select>
              </label>
            </div>
          </>
        )}

        {error && (
          <div className="card" role="alert" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12, borderColor: "var(--bad-bg)" }}>
            <span style={{ color: "var(--bad)" }}>{error.text}</span>
            {error.topUp && <button className="btn btn-secondary" onClick={topUp}>{t("topUp")}</button>}
          </div>
        )}
      </main>

      {opts && (
        <footer className="screen-foot" style={{ alignItems: "center", gap: 12 }}>
          <span className="dim num" style={{ flex: 1, fontSize: 13 }}>
            {opts.intro_left > 0 ? t("freeIntro", { n: opts.intro_left })
              : opts.daily_left > 0 ? t("freeDaily", { n: opts.daily_left })
              : (
                <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                  <span style={{ fontSize: 15, color: short ? "var(--bad)" : "var(--text)" }}>{t("priceLine", { p: money(price) })}</span>
                  <span className="label">{t("balanceLine", { b: money(opts.balance_uzs) })}</span>
                </span>
              )}
          </span>
          {short
            ? <button className="btn btn-secondary btn-lg" onClick={topUp}>{t("topUp")}</button>
            : <button className="btn btn-primary btn-lg" style={{ padding: "0 24px" }} disabled={!ready} onClick={submit}>{t("generate")}</button>}
        </footer>
      )}
    </div>
  );
}

/** Three honest steps instead of a bare spinner: upload, queue, writing. */
function Progress({ kind, phase, progress, slow, title }: { kind: "file" | "topic"; phase: Phase; progress: number; slow: boolean; title: string }) {
  const steps: [Phase, string][] = [
    ...(kind === "file" ? [["uploading", t("uploading")] as [Phase, string]] : []),
    ["queued", t("queued")], ["processing", t("generating")]];
  const at = steps.findIndex(([p]) => p === phase);
  return (
    <div className="screen">
      <header style={{ padding: "16px 20px 8px" }}>
        <h1 style={{ fontSize: 17, fontWeight: 500 }}>{title}</h1>
      </header>
      <main className="screen-body" style={{ justifyContent: "center", gap: 24 }}>
        <ol className="steps">
          {steps.map(([p, label], i) => {
            const state = i < at ? "done" : i === at ? "now" : "next";
            return (
              <li key={p} data-state={state}>
                <span className="dot" aria-hidden="true">{state === "done" ? <Icon name="check" size={14} /> : state === "now" ? <Spinner /> : null}</span>
                <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 8 }}>
                  <span>{label}</span>
                  {p === "uploading" && state === "now" && <div className="bar thin"><i style={{ width: `${Math.round(progress * 100)}%` }} /></div>}
                </span>
                {p === "uploading" && state === "now" && <span className="num muted" style={{ fontSize: 13 }}>{Math.round(progress * 100)}%</span>}
              </li>
            );
          })}
        </ol>
        <p className="dim" style={{ fontSize: 14, textAlign: "center" }}>{t("generatingHint")}</p>
        {slow && <button className="btn btn-secondary" onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>}
      </main>
    </div>
  );
}
