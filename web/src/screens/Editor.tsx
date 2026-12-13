import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { haptic } from "../tg";
import { Icon, LETTERS, toast } from "../ui";

type Q = { question: string; options: string[]; correct: number };
type Draft = { title: string; quiz_time: number; questions: Q[] };

const DRAFT_KEY = "sq_editor_draft";
const blank = (): Q => ({ question: "", options: ["", "", "", ""], correct: 0 });

function loadDraft(): Draft {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || "null");
    if (d && Array.isArray(d.questions) && d.questions.length) return d;
  } catch { /* broken draft */ }
  return { title: "", quiz_time: 30, questions: [blank()] };
}

export default function Editor() {
  const [draft, setDraft] = useState<Draft>(loadDraft);
  const [open, setOpen] = useState(draft.questions.length - 1);
  const [saving, setSaving] = useState(false);

  // Autosave the draft, so closing the app loses nothing.
  useEffect(() => {
    const id = window.setTimeout(() => {
      try { localStorage.setItem(DRAFT_KEY, JSON.stringify(draft)); } catch { /* storage off */ }
    }, 300);
    return () => window.clearTimeout(id);
  }, [draft]);

  const setQ = (i: number, fn: (q: Q) => Q) => setDraft((d) => ({ ...d, questions: d.questions.map((q, k) => (k === i ? fn(q) : q)) }));
  const addQuestion = () => {
    setDraft((d) => ({ ...d, questions: [...d.questions, blank()] }));
    setOpen(draft.questions.length);
  };
  const removeQuestion = (i: number) => {
    setDraft((d) => ({ ...d, questions: d.questions.length > 1 ? d.questions.filter((_, k) => k !== i) : [blank()] }));
    setOpen(Math.max(0, i - 1));
  };

  // What gets saved: empty trailing options dropped, the correct index kept on the same option.
  const cleaned = (q: Q) => {
    const kept = q.options.map((o, i) => ({ o: o.trim(), i })).filter((x) => x.o);
    return { question: q.question.trim(), options: kept.map((x) => x.o), correct: kept.findIndex((x) => x.i === q.correct) };
  };
  const filled = draft.questions.filter((q) => q.question.trim() || q.options.some((o) => o.trim()));

  const validate = (): string | null => {
    if (!draft.title.trim()) return t("errTitle");
    if (!filled.length) return t("errQuestion", { n: 1 });
    for (let i = 0; i < draft.questions.length; i++) {
      const q = draft.questions[i];
      if (!filled.includes(q)) continue;
      const c = cleaned(q);
      if (!c.question || c.options.length < 2 || c.correct < 0) return t("errQuestion", { n: i + 1 });
      if (new Set(c.options.map((o) => o.toLocaleLowerCase())).size !== c.options.length) return t("errRepeat", { n: i + 1 });
    }
    return null;
  };

  const save = async () => {
    const problem = validate();
    if (problem) {
      haptic.bad();
      toast(problem, "bad");
      return;
    }
    setSaving(true);
    try {
      const r = await api.createQuiz({ title: draft.title.trim(), quiz_time: draft.quiz_time, questions: filled.map(cleaned) });
      localStorage.removeItem(DRAFT_KEY);
      haptic.ok();
      toast(t("savedToast"), "ok");
      go({ name: "quiz", id: r.id }, true);
    } catch (e) {
      const err = e as ApiError;
      toast(err.status === 409 ? t("startBotFirst") : err.status === 0 ? t("offline") : t("saveError"), "bad");
      setSaving(false);
    }
  };

  return (
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 20px 8px 12px" }}>
        <button className="icon-btn" aria-label={t("backToLibrary")} onClick={() => (history.length > 1 ? history.back() : go({ name: "create" }, true))}><Icon name="back" /></button>
        <h1 style={{ flex: 1, fontSize: 17, fontWeight: 500 }}>{t("newTest")}</h1>
        <span className="label">{t("draftSaved")}</span>
      </header>

      <main className="screen-body">
        <label className="field">{t("testName")}
          <input className="input" value={draft.title} maxLength={200} placeholder={t("testNamePh")}
            onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))} />
        </label>

        {draft.questions.map((q, i) => i === open ? (
          <section key={i} className="card" aria-label={t("question", { n: i + 1 })} style={{ padding: 16, borderColor: "var(--line2)", display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <span className="label">{t("question", { n: i + 1 })}</span>
              <button className="icon-btn" style={{ width: 32, height: 32 }} aria-label={t("deleteQuestion")} onClick={() => removeQuestion(i)}><Icon name="trash" size={16} /></button>
            </div>
            <textarea className="textarea" aria-label={t("questionText")} maxLength={1000} value={q.question} rows={2}
              onChange={(e) => setQ(i, (x) => ({ ...x, question: e.target.value }))} />
            <div role="radiogroup" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {q.options.map((o, k) => {
                const on = q.correct === k;
                return (
                  <div key={k} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <button role="radio" aria-checked={on} aria-label={t("markCorrect", { x: LETTERS[k] })}
                      onClick={() => { haptic.select(); setQ(i, (x) => ({ ...x, correct: k })); }}
                      className="num" style={{ width: 40, height: 40, flexShrink: 0, borderRadius: 8, fontSize: 13, background: on ? "var(--ok)" : "var(--surf3)", color: on ? "var(--on-ok)" : "var(--text2)", transition: "background-color 120ms var(--ease)" }}>
                      {LETTERS[k]}
                    </button>
                    <input className="input" aria-label={t("optionN", { x: LETTERS[k] })} maxLength={300} value={o}
                      style={{ height: 40, fontSize: 15, background: "var(--surf2)", borderColor: on ? "rgba(92,192,138,0.5)" : "var(--line)" }}
                      onChange={(e) => setQ(i, (x) => ({ ...x, options: x.options.map((v, j) => (j === k ? e.target.value : v)) }))} />
                  </div>
                );
              })}
            </div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              {q.options.length < 10
                ? <button className="btn btn-ghost" style={{ height: 32, fontSize: 13 }} onClick={() => setQ(i, (x) => ({ ...x, options: [...x.options, ""] }))}>{t("addOption")}</button>
                : <span />}
              <span className="label">{t("correctAnswer", { x: "" })}<span className="num" style={{ color: "var(--ok)" }}>{LETTERS[q.correct]}</span></span>
            </div>
          </section>
        ) : (
          <button key={i} className="row-link" onClick={() => setOpen(i)}>
            <span className="num muted" style={{ width: 20, fontSize: 13 }}>{i + 1}</span>
            <span className="ellipsis" style={{ flex: 1, color: q.question.trim() ? "var(--text)" : "var(--text3)" }}>{q.question.trim() || t("questionText")}</span>
            <span className="muted"><Icon name="chevron" size={16} /></span>
          </button>
        ))}

        <button className="btn btn-ghost btn-block" onClick={addQuestion}><Icon name="plus" />{t("addQuestion")}</button>
      </main>

      <footer className="screen-foot" style={{ alignItems: "center", gap: 12 }}>
        <span className="dim" style={{ flex: 1, fontSize: 13 }}>
          {t("qCount", { n: filled.length })} ·{" "}
          <select aria-label={t("time")} value={draft.quiz_time} onChange={(e) => setDraft((d) => ({ ...d, quiz_time: Number(e.target.value) }))}
            style={{ background: "transparent", border: 0, color: "var(--text)", fontFamily: "var(--mono)", fontSize: 13 }}>
            {[15, 30, 45, 60, 90, 120].map((s) => <option key={s} value={s}>{t("secondsShort", { n: s })}</option>)}
          </select>
        </span>
        <button className="btn btn-primary btn-lg" style={{ padding: "0 24px" }} disabled={saving} onClick={save}>{saving ? t("saving") : t("save")}</button>
      </footer>
    </div>
  );
}
