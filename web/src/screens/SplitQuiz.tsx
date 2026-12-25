import { useEffect, useRef, useState } from "react";
import { api, ApiError, uploadForQuiz, type CreateOptions, type Job, type SplitResult } from "../api";
import { partTitle } from "../topics";
import { t, money } from "../i18n";
import { go } from "../router";
import { haptic, openTelegram, tg } from "../tg";
import { Icon, Spinner } from "../ui";

const QUIZ_BOT = "https://t.me/SimpleQuizzer_bot";
const EXTS = ["pdf", "docx", "doc", "txt", "xlsx", "xls", "rtf", "odt"];
const MAX_MB = 20;                     // the chat's split limit
const TIMES = [15, 30, 45, 60, 90, 120];
const ORDERS = ["sequential", "overall", "questions_only", "answers_only", "each_start"] as const;
const POLL_MS = 2000;

type Phase = "pick" | "uploading" | "reading" | "setup" | "building" | "done" | "noQuestions" | "failed" | "aiRunning";

/** "Fayldan quiz" = the chat's "📂 Fayldan quiz tuzish": a ready test file is read by the bot
 *  (parse), the user picks part size / time / name / order here, the bot builds the parts and
 *  one collection (build). Money is taken only at build. */
export default function SplitQuiz() {
  const [phase, setPhase] = useState<Phase>("pick");
  const [progress, setProgress] = useState(0);
  const [jobId, setJobId] = useState<string | null>(null);
  const [res, setRes] = useState<SplitResult | null>(null);
  const [opts, setOpts] = useState<CreateOptions | null>(null);
  const [size, setSize] = useState(0);
  const [time, setTime] = useState(30);
  const [name, setName] = useState("");
  const [order, setOrder] = useState<(typeof ORDERS)[number]>("sequential");
  const [aiN, setAiN] = useState(10);
  const [error, setError] = useState<{ text: string; topUp?: boolean } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    api.createOptions().then(setOpts).catch(() => { /* balance line only */ });
    return () => { alive.current = false; };
  }, []);

  /** Poll a job until `until` says stop. */
  const follow = async (id: string, until: (j: Job) => boolean) => {
    while (alive.current) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      if (!alive.current) return null;
      try {
        const j = await api.job(id);
        if (until(j)) return j;
      } catch { /* try again */ }
    }
    return null;
  };

  const failText = (code: string | null, price = 0) =>
    code === "insufficient_balance" ? { text: t("errInsufficient", { p: money(price) }), topUp: true }
    : code === "atlas_failed" ? { text: t("errAtlas") }
    : { text: t("errGeneration") };

  const upload = async (f: File | undefined) => {
    setError(null);
    if (!f) return;
    const ext = f.name.includes(".") ? f.name.split(".").pop()!.toLowerCase() : "";
    if (!EXTS.includes(ext)) return setError({ text: t("errType") });
    if (f.size > MAX_MB * 1024 * 1024) return setError({ text: t("errTooLarge", { mb: MAX_MB }) });
    haptic.select();
    setPhase("uploading");
    setProgress(0);
    try {
      const { job_id } = await uploadForQuiz(f, {}, setProgress, "/split/file");
      setJobId(job_id);
      setPhase("reading");
      const j = await follow(job_id, (x) => x.status === "parsed" || x.status === "failed");
      if (!j) return;
      if (j.status === "failed") {
        haptic.bad();
        setPhase(j.error === "no_questions" ? "noQuestions" : "failed");
        if (j.error !== "no_questions") setError(failText(j.error));
        return;
      }
      haptic.ok();
      const r = j.result!;
      setRes(r);
      setSize(r.sizes.length > 1 ? r.sizes[1].size : r.total);
      setName(f.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim().slice(0, 80));
      setPhase("setup");
    } catch (e) {
      const err = e as ApiError;
      haptic.bad();
      setPhase("failed");
      setError(err.status === 413 ? { text: t("errTooLarge", { mb: MAX_MB }) }
        : err.status === 415 ? { text: t("errType") }
        : err.status === 429 ? { text: t("errBusy") }
        : err.status === 409 ? { text: t("startBotFirst") }
        : err.status === 0 ? { text: t("offline") }
        : { text: t("errGeneration") });
    }
  };

  const confirm = async () => {
    if (!jobId || !res) return;
    if (name.trim().length < 3) return setError({ text: t("errNameShort") });
    setError(null);
    haptic.select();
    try {
      await api.splitConfirm(jobId, { batch_size: size, quiz_time: time, title: name.trim(), randomize: order });
      setPhase("building");
      const j = await follow(jobId, (x) => x.status === "done" || x.status === "failed");
      if (!j) return;
      if (j.status === "failed") {
        haptic.bad();
        setPhase("setup");
        setError(failText(j.error, res.price_uzs));
        return;
      }
      haptic.ok();
      setRes(j.result!);
      setPhase("done");
    } catch (e) {
      const err = e as ApiError;
      haptic.bad();
      setPhase("setup");
      setError(err.status === 402 ? { text: t("errInsufficient", { p: money(res.price_uzs) }), topUp: true }
        : err.status === 0 ? { text: t("offline") } : { text: t("errGeneration") });
    }
  };

  const makeAi = async () => {
    if (!jobId) return;
    setError(null);
    try {
      const { job_id } = await api.splitToAi(jobId, { questions: aiN, lang: "auto", quiz_time: 30 });
      setPhase("aiRunning");
      const j = await follow(job_id, (x) => x.status === "done" || x.status === "failed");
      if (!j) return;
      if (j.status === "done" && j.quiz_id) { haptic.ok(); go({ name: "quiz", id: j.quiz_id }, true); return; }
      setPhase("noQuestions");
      setError(failText(j.error));
    } catch (e) {
      const err = e as ApiError;
      setError(err.status === 402 ? { text: t("errInsufficient", { p: money(aiN <= 20 ? 3000 : 4000) }), topUp: true }
        : err.status === 429 ? { text: t("errBusy") } : { text: t("errGeneration") });
    }
  };

  const topUp = () => {
    openTelegram(`${QUIZ_BOT}?start=topup`);
    if (tg?.initData) setTimeout(() => tg?.close(), 300);
  };

  const back = () => (history.length > 1 ? history.back() : go({ name: "create" }, true));
  const short = !!res && !!opts && opts.balance_uzs < res.price_uzs;

  // ── progress screens ──
  if (phase === "uploading" || phase === "reading" || phase === "building" || phase === "aiRunning") {
    const steps: [string, string][] = phase === "building"
      ? [["building", t("building")]]
      : phase === "aiRunning" ? [["ai", t("generating")]]
      : [["uploading", t("uploading")], ["reading", t("reading")]];
    const at = phase === "reading" ? 1 : 0;
    return (
      <div className="screen">
        <header style={{ padding: "16px 20px 8px" }}><h1 style={{ fontSize: 17, fontWeight: 500 }}>{t("newFileTitle")}</h1></header>
        <main className="screen-body" style={{ justifyContent: "center", gap: 24 }}>
          <ol className="steps">
            {steps.map(([k, label], i) => {
              const state = i < at ? "done" : i === at ? "now" : "next";
              return (
                <li key={k} data-state={state}>
                  <span className="dot" aria-hidden="true">{state === "done" ? <Icon name="check" size={14} /> : state === "now" ? <Spinner /> : null}</span>
                  <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 8 }}>
                    <span>{label}</span>
                    {k === "uploading" && state === "now" && <div className="bar thin"><i style={{ width: `${Math.round(progress * 100)}%` }} /></div>}
                  </span>
                  {k === "uploading" && state === "now" && <span className="num muted" style={{ fontSize: 13 }}>{Math.round(progress * 100)}%</span>}
                </li>
              );
            })}
          </ol>
          <p className="dim" style={{ fontSize: 14, textAlign: "center" }}>{t("generatingHint")}</p>
        </main>
      </div>
    );
  }

  // ── collection ready ──
  if (phase === "done" && res) {
    const parts = res.parts || [];
    return (
      <div className="screen">
        <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 20px 8px 12px" }}>
          <button className="icon-btn" aria-label={t("backToLibrary")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
          <h1 style={{ flex: 1, fontSize: 17, fontWeight: 500 }}>{t("collectionReady")}</h1>
        </header>
        <main className="screen-body">
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <h2 className="h2" style={{ fontSize: 20 }}>{name}</h2>
            <span className="label">{t("partsSummary", { n: parts.length, q: parts.reduce((a, p) => a + p.size, 0) })}</span>
          </div>
          {parts.map((p, i) => (
            <button key={p.quiz_id} className="row-link" onClick={() => go({ name: "quiz", id: p.quiz_id })}>
              <span className="ellipsis" style={{ flex: 1, minWidth: 0, textAlign: "left" }}>{partTitle(parts, i)}</span>
              <span className="label">{t("questionsN", { n: p.size })}</span>
              <span className="muted"><Icon name="chevron" /></span>
            </button>
          ))}
        </main>
        <footer className="screen-foot">
          <button className="btn btn-secondary btn-lg btn-block" onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>
        </footer>
      </div>
    );
  }

  return (
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 20px 8px 12px" }}>
        <button className="icon-btn" aria-label={t("create")} onClick={back}><Icon name="back" /></button>
        <h1 style={{ flex: 1, fontSize: 17, fontWeight: 500 }}>{t("newFileTitle")}</h1>
      </header>

      <main className="screen-body" style={{ gap: 24 }}>
        <input ref={fileInput} type="file" hidden accept={EXTS.map((x) => "." + x).join(",")}
          onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />

        {(phase === "pick" || phase === "failed") && (
          <button className="dropzone" onClick={() => fileInput.current?.click()}>
            <span className="dim"><Icon name="upload" size={24} /></span>
            <span style={{ fontWeight: 500 }}>{t("pickFile")}</span>
            <span className="label">{t("splitHint")}</span>
          </button>
        )}

        {phase === "pick" && <PickGuide />}

        {phase === "noQuestions" && (
          <section className="card pad" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <h2 className="h2">{t("noQuestionsTitle")}</h2>
              <p className="dim" style={{ fontSize: 14 }}>{t("noQuestionsText")}</p>
            </div>
            <div className="field">{t("questionsCount")}
              <div className="seg" role="radiogroup" aria-label={t("questionsCount")}>
                {(opts?.counts || [5, 10, 15, 20, 25, 30]).map((c) => (
                  <button key={c} role="radio" aria-checked={aiN === c} onClick={() => setAiN(c)}>{c}</button>
                ))}
              </div>
            </div>
            <button className="btn btn-primary btn-block" onClick={makeAi}>{t("aiFromFile")}</button>
            <button className="btn btn-secondary btn-block" onClick={() => { setPhase("pick"); setError(null); }}>{t("pickAnother")}</button>
          </section>
        )}

        {phase === "setup" && res && (
          <>
            <section className="card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span className="steps-ok" aria-hidden="true"><Icon name="check" size={14} /></span>
                <span style={{ fontWeight: 500, fontSize: 16 }}>{t("foundN", { n: res.total })}</span>
              </div>
              {res.format && <span className="label">{t("formatLine", { f: res.format })}</span>}
              {!!res.topics?.length && (
                <div className="split-topics">
                  <b>📑 {t("topicsN", { n: res.topics.length })}</b>
                  <ul>{res.topics.map((x, i) => (
                    <li key={i}><span className="ellipsis">{x.name || t("topicOther")}</span><span className="num">{x.size}</span></li>
                  ))}</ul>
                  <span className="label">{t("topicsNote")}</span>
                </div>
              )}
              {res.atlas && <span className="label">{t("atlasNote")}</span>}
              {res.guessed && <p style={{ fontSize: 13, color: "var(--accent)" }}>{t("guessedNote")}</p>}
              {!res.guessed && res.no_answer > 0 && <p className="dim" style={{ fontSize: 13 }}>{t("skippedNote", { n: res.no_answer })}</p>}
            </section>

            {res.sizes.length > 1 && (
              <div className="field">{t("partSize")}
                <div className="seg wide" role="radiogroup" aria-label={t("partSize")}>
                  {res.sizes.map((x) => (
                    <button key={x.size} role="radio" aria-checked={size === x.size} onClick={() => { haptic.select(); setSize(x.size); }}>
                      {res.topics?.length && x.size === res.total ? t("sizeTopics", { p: x.parts }) : x.parts === 1 ? t("allParts") : t("sizeParts", { s: x.size, p: x.parts })}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="field">{t("time")}
              <div className="seg" role="radiogroup" aria-label={t("time")}>
                {TIMES.map((s) => (
                  <button key={s} role="radio" aria-checked={time === s} onClick={() => { haptic.select(); setTime(s); }}>{s}s</button>
                ))}
              </div>
            </div>

            <label className="field">{t("splitName")}
              <input className="input" value={name} maxLength={200} placeholder={t("splitNamePh")} onChange={(e) => setName(e.target.value)} />
            </label>

            <div className="field">{t("order")}
              <div className="radio-list" role="radiogroup" aria-label={t("order")}>
                {ORDERS.map((o) => (
                  <button key={o} role="radio" aria-checked={order === o} onClick={() => { haptic.select(); setOrder(o); }}>
                    <span className="radio-dot" aria-hidden="true" />{t(`rand_${o}` as Parameters<typeof t>[0])}
                  </button>
                ))}
              </div>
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

      {phase === "setup" && res && (
        <footer className="screen-foot" style={{ alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2 }}>
            <span className="num" style={{ fontSize: 15, color: short ? "var(--bad)" : "var(--text)" }}>{t("priceLine", { p: money(res.price_uzs) })}</span>
            {opts && <span className="label num">{t("balanceLine", { b: money(opts.balance_uzs) })}</span>}
          </span>
          {short
            ? <button className="btn btn-secondary btn-lg" onClick={topUp}>{t("topUp")}</button>
            : <button className="btn btn-primary btn-lg" style={{ padding: "0 24px" }} onClick={confirm}>{t("confirmSplit")}</button>}
        </footer>
      )}
    </div>
  );
}

/** What the empty pick screen explains: the three steps, file types and every way to mark the
 *  right answer (same list as the chat's format guide in handlers/split_formats.py). */
function PickGuide() {
  const q = t("exQ"), r = t("exR"), w = t("exW");
  const formats: { title: string; example?: string; text?: string }[] = [
    { title: t("fmtMarker"), example: `1. ${q}\nA) ${w}\n*B) ${r}\nC) ${w}` },
    { title: t("fmtAnswerLine"), example: `1. ${q}\nA) ${w}\nB) ${r}\nC) ${w}\n${t("exAns")}: B` },
    { title: t("fmtKey"), example: `1. ${q}\nA) ${r}\nB) ${w}\n2. ${q} 2\nA) ${w}\nB) ${r}\n\n${t("exKey")}: 1-A, 2-B` },
    { title: t("fmtHemis"), example: `${q}\n====\n#${r}\n====\n${w}\n====\n${w} 2\n++++` },
    { title: t("fmtPlusMinus"), example: `? ${q}\n+ ${r}\n- ${w}\n- ${w} 2` },
    { title: t("fmtStyled"), text: t("fmtStyledText") },
    { title: t("fmtTable"), text: t("fmtTableText") },
  ];
  return (
    <>
      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="h2">{t("howTitle")}</h2>
        <ol className="how">
          {[t("how1"), t("how2"), t("how3")].map((s, i) => (
            <li key={i}><span className="how-n">{i + 1}</span><span>{s}</span></li>
          ))}
        </ol>
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12 }}>
          <h2 className="h2">{t("filesTitle")}</h2>
          <span className="label">{t("filesLimit", { mb: MAX_MB })}</span>
        </div>
        <div className="ext-chips">
          {EXTS.map((x) => <span key={x} className="ext-chip">.{x}</span>)}
        </div>
      </section>

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <h2 className="h2">{t("formatsTitle")}</h2>
        <div className="fmt-list">
          {formats.map((f, i) => (
            <details key={i} open={i === 0}>
              <summary><span>{f.title}</span><Icon name="chevron" size={16} /></summary>
              {f.example ? <pre>{f.example}</pre> : <p>{f.text}</p>}
            </details>
          ))}
        </div>
        <p className="label">{t("formatsNote")}</p>
      </section>
    </>
  );
}
