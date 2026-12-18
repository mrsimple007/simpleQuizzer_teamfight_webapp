import { useEffect } from "react";
import { api } from "../api";
import { t, duration } from "../i18n";
import { go } from "../router";
import { getLastResult } from "../store";
import { confirmDialog, shareQuiz, shareToGroup } from "../tg";
import { Icon, toast } from "../ui";

export default function Result() {
  const r = getLastResult();
  useEffect(() => {
    if (!r) go({ name: "library" }, true);
  }, [r]);
  if (!r) return null;

  const pct = r.total ? Math.round((r.correct / r.total) * 100) : 0;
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

  return (
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "12px 12px 0 20px", gap: 8 }}>
        <span className="label ellipsis">{r.title}</span>
        <button className="icon-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
      </header>

      <main className="screen-body" style={{ gap: 24 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <h1 style={{ fontSize: 15, fontWeight: 400 }} className="dim">{r.mode === "review" ? t("reviewDone") : t("testDone")}</h1>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
            <span className="num" style={{ fontSize: 64, fontWeight: 500, lineHeight: 1, letterSpacing: "-0.03em", color: "var(--accent)" }}>{pct}%</span>
            <span className="dim" style={{ fontSize: 14 }}>{t("rightOf", { a: r.correct, b: r.total })}</span>
          </div>
        </div>

        <section className="card" aria-label={t("question", { n: "" })} style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`, gap: 3 }}>
            {r.cells.map((c, i) => (
              <span key={i} title={String(i + 1)} style={{ aspectRatio: "1", borderRadius: 3, background: c === "ok" ? "var(--ok)" : c === "bad" ? "var(--bad)" : "#3a3a40", opacity: c === "ok" ? 0.85 : 1 }} />
            ))}
          </div>
          <div className="dim" style={{ display: "flex", gap: 16, fontSize: 13, flexWrap: "wrap" }}>
            <Legend color="var(--ok)" label={t("right")} />
            <Legend color="var(--bad)" label={t("wrong")} />
            <Legend color="#3a3a40" label={t("skipped")} />
          </div>
        </section>

        <dl style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
          <Stat label={t("wrong")} value={String(r.wrong)} />
          <Stat label={t("skipped")} value={String(r.skipped)} />
          <Stat label={t("time")} value={duration(r.seconds)} />
        </dl>
      </main>

      <footer className="screen-foot" style={{ flexDirection: "column" }}>
        {r.wrong > 0 && (
          <button className="btn btn-primary btn-lg btn-block" onClick={() => go({ name: "mistakes", quizId: r.quizId }, true)}>
            {t("reviewMistakesN", { n: r.wrong })}
          </button>
        )}
        {r.mode === "quiz" ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 8 }}>
            <button className="btn btn-secondary" onClick={restart}><Icon name="rotate" />{t("restart")}</button>
            <button className="btn btn-secondary" onClick={share}><Icon name="send" />{t("share")}</button>
            <button className="btn btn-secondary" style={{ gridColumn: "1 / -1" }} onClick={toGroup}><Icon name="users" />{t("shareGroup")}</button>
          </div>
        ) : (
          <button className={`btn ${r.wrong > 0 ? "btn-secondary" : "btn-primary btn-lg"} btn-block`} onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>
        )}
      </footer>
    </div>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return <span style={{ display: "flex", alignItems: "center", gap: 6 }}><span style={{ width: 8, height: 8, borderRadius: 2, background: color }} />{label}</span>;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="card" style={{ padding: 12, borderRadius: 12 }}>
      <dt className="label">{label}</dt>
      <dd className="num" style={{ marginTop: 4, fontSize: 22 }}>{value}</dd>
    </div>
  );
}
