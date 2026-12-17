import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type Library as Lib, type LibraryTest, type Me, type Quiz } from "../api";
import { t, money, shortDate } from "../i18n";
import { go } from "../router";
import { Icon } from "../ui";

type Tab = "tests" | "cols" | "miss";

export default function Library({ me }: { me: Me }) {
  const [lib, setLib] = useState<Lib | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab | null>(null);   // null: To'plamlar if there are any
  const [q, setQ] = useState("");
  const [openCol, setOpenCol] = useState<string | null>(null);

  const activeTab: Tab = tab ?? (lib && lib.collections.length ? "cols" : "tests");

  const load = () => {
    setErr(null);
    api.library().then(setLib).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);

  const needle = q.trim().toLocaleLowerCase();
  const match = (title: string) => !needle || title.toLocaleLowerCase().includes(needle);
  const tests = useMemo(() => (lib?.tests || []).filter((x) => match(x.title)), [lib, needle]);
  const cols = useMemo(() => (lib?.collections || []).filter((x) => match(x.title)), [lib, needle]);
  const miss = useMemo(() => (lib?.tests || []).filter((x) => x.mistakes > 0 && match(x.title)), [lib, needle]);

  return (
    <div className="page">
      <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <h1 className="h1">{t("library")}</h1>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span className="num dim" style={{ fontSize: 13 }}>{money(me.balance_uzs)} {t("sum")}</span>
          <span aria-hidden="true" style={{ width: 32, height: 32, borderRadius: "50%", background: "var(--surf3)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, color: "var(--text2)" }}>
            {(me.first_name || "?")[0].toUpperCase()}
          </span>
        </div>
      </header>

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}

      {!lib && !err && <Skeleton />}

      {lib && lib.continue && <ContinueCard test={lib.continue} />}

      <button className="row-link" onClick={() => go({ name: "avtotest", lang: me.language === "ru" ? "ru" : "uz" })}>
        <span aria-hidden="true">🚗</span>
        <span style={{ flex: 1, display: "flex", flexDirection: "column" }}>
          <span style={{ fontWeight: 500 }}>{t("avtotest")}</span>
          <span className="label">{t("avtEntry")}</span>
        </span>
        <span className="muted"><Icon name="chevron" /></span>
      </button>

      {lib && lib.mistakes_total > 0 && (
        <button className="row-link" onClick={() => go({ name: "mistakes" })}>
          <span className="dim"><Icon name="rotate" /></span>
          <span style={{ flex: 1 }}>{t("toReview", { n: lib.mistakes_total })}</span>
          <span className="muted"><Icon name="chevron" /></span>
        </button>
      )}

      {lib && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="tabs" role="tablist">
            {([["cols", t("collections"), lib.collections.length], ["tests", t("tests"), lib.tests.length], ["miss", t("mistakes"), lib.mistakes_total]] as const).map(([id, label, n]) => (
              <button key={id} role="tab" aria-selected={activeTab === id} onClick={() => setTab(id)}>
                {label}<span className="num">{n}</span>
              </button>
            ))}
          </div>

          {lib.tests.length + lib.collections.length > 6 && (
            <label style={{ display: "flex", alignItems: "center", gap: 8, height: 40, padding: "0 12px", borderRadius: 10, background: "var(--surf)", border: "1px solid var(--line)" }}>
              <span className="muted"><Icon name="search" size={16} /></span>
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} aria-label={t("search")}
                style={{ flex: 1, minWidth: 0, background: "transparent", border: 0, outline: "none", fontSize: 15 }} />
            </label>
          )}

          <div style={{ display: "flex", flexDirection: "column" }}>
            {activeTab === "tests" && (tests.length ? tests.map((x) => <TestRow key={x.quiz_id} test={x} />) : <Empty searching={!!needle} />)}
            {activeTab === "cols" && (cols.length ? cols.map((c) => (
              <div key={c.id}>
                <button className="list-row" aria-expanded={openCol === c.id} onClick={() => setOpenCol(openCol === c.id ? null : c.id)}>
                  <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
                    <span className="ellipsis" style={{ fontWeight: 500 }}>{c.title}</span>
                    <span className="label">{t("questionsN", { n: c.total })} · {t("partsN", { n: c.parts.length })}</span>
                  </span>
                  <span className="muted" style={{ transform: openCol === c.id ? "rotate(90deg)" : "none", transition: "transform 200ms var(--ease)" }}><Icon name="chevron" /></span>
                </button>
                {openCol === c.id && (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(96px, 1fr))", gap: 8, padding: "8px 8px 16px" }}>
                    {c.parts.map((pid, i) => (
                      <button key={pid} className="btn btn-secondary" onClick={() => go({ name: "quiz", id: pid })}>{t("partN", { n: i + 1 })}</button>
                    ))}
                  </div>
                )}
              </div>
            )) : <Empty searching={!!needle} />)}
            {activeTab === "miss" && (miss.length ? miss.map((x) => (
              <button key={x.quiz_id} className="list-row" onClick={() => go({ name: "mistakes", quizId: x.quiz_id })}>
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
                  <span className="ellipsis" style={{ fontWeight: 500 }}>{x.title}</span>
                  <span className="label">{t("mistakesN", { n: x.mistakes })}</span>
                </span>
                <span className="dim" style={{ fontSize: 13 }}>{t("review")}</span>
              </button>
            )) : <p className="empty">{needle ? t("emptySearch") : t("noMistakes")}</p>)}
          </div>
        </section>
      )}
    </div>
  );
}

function ContinueCard({ test }: { test: LibraryTest }) {
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  useEffect(() => { api.quiz(test.quiz_id).then(setQuiz).catch(() => {}); }, [test.quiz_id]);
  // the last answers before the current question, as small coloured boxes
  const chips = useMemo(() => {
    if (!quiz) return [];
    const qs = quiz.questions;
    const cur = qs.findIndex((x) => !x.answer);
    const end = cur === -1 ? qs.length : cur;
    const from = Math.max(0, end - 7);
    const out = qs.slice(from, end).map((x, i) => ({
      n: from + i + 1,
      cls: sameSet(x.answer, x.correct) ? "ok" : "bad",
    }));
    if (cur !== -1) out.push({ n: cur + 1, cls: "cur" });
    return out;
  }, [quiz]);
  const pct = test.total ? Math.round((test.answered / test.total) * 100) : 0;
  return (
    <section className="card pad" aria-label={t("continue")} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
        <span className="label">{t("continue")}</span>
        <span style={{ fontSize: 18, fontWeight: 500, lineHeight: 1.3 }}>{test.title}</span>
      </div>
      {chips.length > 0 && (
        <div style={{ display: "flex", gap: 4 }} aria-hidden="true">
          {chips.map((c) => <span key={c.n} className={`chip sm ${c.cls}`}>{c.n}</span>)}
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }} className="dim">
          <span><span className="num" style={{ color: "var(--text)" }}>{test.answered}</span> / <span className="num">{test.total}</span></span>
          {test.wrong > 0 && <span>{t("mistakesN", { n: test.wrong })}</span>}
        </div>
        <div className="bar"><i style={{ width: pct + "%" }} /></div>
      </div>
      <button className="btn btn-primary btn-lg btn-block" onClick={() => go({ name: "quiz", id: test.quiz_id })}>{t("continue")}</button>
    </section>
  );
}

function TestRow({ test }: { test: LibraryTest }) {
  const pct = test.total ? Math.min(100, Math.round((test.answered / test.total) * 100)) : 0;
  const done = !!test.finished_at || pct === 100;
  const meta = [t("questionsN", { n: test.total }), shortDate(test.last_activity)];
  if (test.mistakes) meta.push(t("mistakesN", { n: test.mistakes }));
  return (
    <button className="list-row" onClick={() => go({ name: "quiz", id: test.quiz_id })}>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
        <span className="ellipsis" style={{ fontWeight: 500 }}>{test.title}</span>
        <span className="label">{meta.join(" · ")}</span>
      </span>
      <span style={{ width: 64, display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 6 }}>
        <span className="num dim" style={{ fontSize: 13 }}>{pct}%</span>
        <span className="bar thin" style={{ width: 64 }}><i style={{ width: pct + "%", background: done ? "var(--ok)" : "var(--text2)" }} /></span>
      </span>
    </button>
  );
}

function Empty({ searching }: { searching: boolean }) {
  if (searching) return <p className="empty">{t("emptySearch")}</p>;
  return (
    <div className="empty">
      <p className="h2">{t("emptyTitle")}</p>
      <p style={{ maxWidth: 320 }}>{t("emptyText")}</p>
      <button className="btn btn-primary" style={{ marginTop: 8 }} onClick={() => go({ name: "create" })}>{t("emptyAction")}</button>
    </div>
  );
}

function Skeleton() {
  return (
    <div aria-hidden="true" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="skel" style={{ height: 200, borderRadius: 16 }} />
      <div className="skel" style={{ height: 48, borderRadius: 12 }} />
      {[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 56 }} />)}
    </div>
  );
}

export function sameSet(a?: number[], b?: number[]): boolean {
  if (!a || !b || a.length !== b.length) return false;
  const s = new Set(a);
  return b.every((x) => s.has(x));
}
