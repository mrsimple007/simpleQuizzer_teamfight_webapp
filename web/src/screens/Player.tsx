import { useEffect, useRef, useState } from "react";
import { api, ApiError, imageUrl, type Question } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { addTime, setLastResult, takeTime, type Cell } from "../store";
import { confirmDialog, guardPlaying, haptic } from "../tg";
import { Icon, LETTERS, Spinner, toast } from "../ui";
import { sameSet } from "./Library";

type Props = { quizId?: string; review?: boolean };

export default function Player({ quizId, review = false }: Props) {
  const [title, setTitle] = useState("");
  const [qs, setQs] = useState<Question[] | null>(null);
  const [pos, setPos] = useState(0);
  const [picked, setPicked] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const started = useRef(Date.now());
  const finished = useRef(false);
  const timeKey = review ? "" : quizId || "";

  const load = () => {
    setErr(null);
    setQs(null);
    const p = review
      ? api.mistakes(quizId).then((r) => {
          setTitle(quizId ? r.items[0]?.quiz_title || t("mistakes") : t("mistakes"));
          return r.items;
        })
      : api.quiz(quizId!).then((r) => {
          setTitle(r.title);
          return r.questions;
        });
    p.then((items) => {
      setQs(items);
      const first = items.findIndex((x) => !x.answer);
      setPos(first === -1 ? Math.max(0, items.length - 1) : first);
    }).catch((e: ApiError) => setErr(e.status === 404 ? t("notFound") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, [quizId, review]);

  // No swipe-to-close while playing; keep the time spent for the result.
  useEffect(() => {
    guardPlaying(true);
    started.current = Date.now();
    return () => {
      guardPlaying(false);
      if (timeKey && !finished.current) addTime(timeKey, (Date.now() - started.current) / 1000);
    };
  }, [timeKey]);

  // Keep the current chip in view.
  const stripRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    stripRef.current?.querySelector<HTMLElement>('[aria-current="step"]')?.scrollIntoView({ block: "nearest", inline: "center" });
    setPicked([]);
  }, [pos, qs?.length]);

  if (err) {
    return (
      <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}>
        <Icon name="alert" size={24} />
        <p className="h2">{err}</p>
        <button className="btn btn-secondary" onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>
      </div>
    );
  }
  if (!qs) return <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}><Spinner /></div>;
  if (!qs.length) {
    return (
      <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}>
        <p className="h2">{review ? t("noMistakes") : t("notFound")}</p>
        <button className="btn btn-secondary" onClick={() => go({ name: "library" }, true)}>{t("backToLibrary")}</button>
      </div>
    );
  }

  const q = qs[pos];
  const answered = !!q.answer;
  const isLast = pos === qs.length - 1;
  const doneCount = qs.filter((x) => x.answer).length;

  const submit = async (choice: number[]) => {
    if (answered || busy || !choice.length) return;
    setBusy(true);
    try {
      const r = review
        ? await api.mistakeAnswer(q.quiz_id!, q.q_key!, choice)
        : await api.answer(quizId!, q.idx, choice);
      (r.is_correct ? haptic.ok : haptic.bad)();
      setQs((prev) => prev!.map((x, i) => (i === pos ? { ...x, answer: choice, correct: r.correct, explanation: r.explanation } : x)));
    } catch (e) {
      if (!q.multiple) setPicked([]);
      toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  const tapOption = (i: number) => {
    if (answered || busy) return;
    haptic.select();
    if (q.multiple) setPicked((p) => (p.includes(i) ? p.filter((x) => x !== i) : [...p, i]));
    else {
      setPicked([i]);          // shows the choice at once, before the server answers
      submit([i]);
    }
  };

  const finish = async () => {
    if (!doneCount) {   // nothing answered: nothing to save, just leave
      go({ name: "library" }, true);
      return;
    }
    const left = qs.length - doneCount;
    if (left > 0 && !(await confirmDialog(t("finishConfirm", { n: left })))) return;
    const cells: Cell[] = qs.map((x) => (!x.answer ? "skip" : sameSet(x.answer, x.correct) ? "ok" : "bad"));
    const correct = cells.filter((c) => c === "ok").length;
    const wrong = cells.filter((c) => c === "bad").length;
    let seconds = (Date.now() - started.current) / 1000;
    if (!review) {
      setBusy(true);
      try {
        const total = takeTime(quizId!) + seconds;
        started.current = Date.now();   // this visit's time is now counted in `total`
        seconds = total;
        await api.finish(quizId!, Math.round(total));
        finished.current = true;
      } catch (e) {
        setBusy(false);
        toast((e as ApiError).status === 0 ? t("offline") : t("saveError"), "bad");
        return;
      }
    }
    setLastResult({ mode: review ? "review" : "quiz", quizId, title, correct, wrong, skipped: cells.length - correct - wrong, total: cells.length, seconds, cells });
    go({ name: "result" }, true);
  };

  const shuffle = async () => {
    if (!(await confirmDialog(t("shuffleConfirm")))) return;
    try {
      await api.reset(quizId!, true);
      takeTime(quizId!);
      load();
    } catch {
      toast(t("loadError"), "bad");
    }
  };

  const verdict = answered ? sameSet(q.answer, q.correct) : null;

  return (
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 12px 8px" }}>
        <button className="icon-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", alignItems: "center", gap: 2 }}>
          <span className="label ellipsis" style={{ maxWidth: "100%" }}>{title}</span>
          <span className="num" style={{ fontSize: 14 }}>{pos + 1} / {qs.length}</span>
        </div>
        {!review
          ? <button className="icon-btn" aria-label={t("shuffle")} onClick={shuffle}><Icon name="shuffle" /></button>
          : <span style={{ width: 40 }} />}
      </header>

      <div className="bar thin" style={{ margin: "0 20px" }}><i style={{ width: (doneCount / qs.length) * 100 + "%" }} /></div>

      <nav ref={stripRef} aria-label="Savollar" style={{ display: "flex", gap: 6, padding: "16px 20px 4px", overflowX: "auto", scrollbarWidth: "none" }}>
        {qs.map((x, i) => {
          const cls = i === pos ? "cur" : !x.answer ? "" : sameSet(x.answer, x.correct) ? "ok" : "bad";
          return (
            <button key={i} className={`chip ${cls}`} aria-current={i === pos ? "step" : undefined} aria-label={t("question", { n: i + 1 })} onClick={() => setPos(i)}>
              {i + 1}
            </button>
          );
        })}
      </nav>

      <main className="screen-body" style={{ paddingTop: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="label">
            {review && q.quiz_title && !quizId ? q.quiz_title : t("question", { n: pos + 1 })}
          </span>
          <h2 style={{ fontSize: 20, fontWeight: 500, lineHeight: 1.4, overflowWrap: "anywhere" }}>{q.question}</h2>
          {q.has_image && <QImage path={review && q.quiz_id && q.q_key
            ? `/mistake-image/${encodeURIComponent(q.quiz_id)}/${encodeURIComponent(q.q_key)}`
            : `/image/${encodeURIComponent(quizId || "")}/${q.idx}`} />}
          {q.multiple && !answered && <p className="label">{t("pickSeveral")}</p>}
        </div>

        <div role={q.multiple ? "group" : "radiogroup"} style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {q.options.map((opt, i) => {
            let cls = "";
            if (answered) {
              if (q.correct?.includes(i)) cls = "ok";
              else if (q.answer?.includes(i)) cls = "bad";
              else cls = "fade";
            } else if (picked.includes(i)) cls = "sel";
            return (
              <button key={i} className={`opt ${cls}`} disabled={answered || busy}
                role={q.multiple ? "checkbox" : "radio"} aria-checked={answered ? q.answer?.includes(i) : picked.includes(i)}
                onClick={() => tapOption(i)}>
                <span className="key">{LETTERS[i]}</span>
                <span className="txt">{opt}</span>
              </button>
            );
          })}
        </div>

        {answered && (
          <div className="card" style={{ padding: 16, display: "flex", flexDirection: "column", gap: 6 }}>
            <span style={{ fontSize: 14, fontWeight: 500, color: verdict ? "var(--ok)" : "var(--bad)" }}>
              {verdict ? t("correctV") : t("wrongV", { x: (q.correct || []).map((i) => LETTERS[i]).join(", ") })}
            </span>
            {q.explanation && <p className="dim" style={{ fontSize: 14, lineHeight: 1.55 }}>{q.explanation}</p>}
          </div>
        )}
      </main>

      <footer className="screen-foot">
        {q.multiple && !answered ? (
          <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={!picked.length || busy} onClick={() => submit(picked)}>{t("check")}</button>
        ) : (
          <>
            {!isLast && <button className="btn btn-secondary btn-lg" onClick={finish} disabled={busy}>{t("finish")}</button>}
            <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={busy}
              onClick={() => (isLast ? finish() : setPos(pos + 1))}>
              {isLast ? t("finish") : t("nextQuestion")}
            </button>
          </>
        )}
      </footer>
    </div>
  );
}

/** The question's picture; while it loads a fixed-height box, on failure the old note. */
function QImage({ path }: { path: string }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let url: string | null = null;
    let live = true;
    setSrc(null);
    setFailed(false);
    imageUrl(path)
      .then((u) => { url = u; if (live) setSrc(u); else URL.revokeObjectURL(u); })
      .catch(() => live && setFailed(true));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [path]);
  if (failed) {
    return <p className="label" style={{ display: "flex", gap: 6, alignItems: "center" }}><Icon name="image" size={16} />{t("imageNote")}</p>;
  }
  if (!src) return <div className="card" aria-busy="true" style={{ height: 180, display: "flex", alignItems: "center", justifyContent: "center" }}><Spinner /></div>;
  return <img src={src} alt="" style={{ width: "100%", maxHeight: 360, objectFit: "contain", borderRadius: 12, background: "var(--surf2)" }}
    onContextMenu={(e) => e.preventDefault()} draggable={false} />;
}
