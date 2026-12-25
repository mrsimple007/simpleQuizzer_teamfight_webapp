import { useEffect, useRef, useState } from "react";
import { api, ApiError, imageUrl, type AttResult, type Question } from "../api";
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
    let att: AttResult | undefined;
    if (!review) {
      setBusy(true);
      try {
        const total = takeTime(quizId!) + seconds;
        started.current = Date.now();   // this visit's time is now counted in `total`
        seconds = total;
        att = (await api.finish(quizId!, Math.round(total))).attestation;
        finished.current = true;
      } catch (e) {
        setBusy(false);
        toast((e as ApiError).status === 0 ? t("offline") : t("saveError"), "bad");
        return;
      }
    }
    setLastResult({ mode: review ? "review" : "quiz", quizId, title, correct, wrong, skipped: cells.length - correct - wrong, total: cells.length, seconds, cells, att });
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

  const okCount = qs.filter((x) => x.answer && sameSet(x.answer, x.correct)).length;
  const badCount = qs.filter((x) => x.answer && !sameSet(x.answer, x.correct)).length;

  return (
    <div className="screen player">
      <header className="pl-head">
        <button className="pl-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
        <div className="pl-title">
          <span className="ellipsis">{title}</span>
          <span className="pl-count num">{pos + 1}<i>/{qs.length}</i></span>
        </div>
        {!review
          ? <button className="pl-btn" aria-label={t("shuffle")} onClick={shuffle}><Icon name="shuffle" /></button>
          : <span style={{ width: 44 }} />}
      </header>

      <div className="pl-progress">
        <div className="bar"><i style={{ width: (doneCount / qs.length) * 100 + "%" }} /></div>
        <span className="pl-score ok num" aria-label={t("correctV")}>✓ {okCount}</span>
        <span className="pl-score bad num" aria-label={t("wrongShort")}>✗ {badCount}</span>
      </div>

      <nav ref={stripRef} className="pl-strip" aria-label="Savollar">
        {qs.map((x, i) => {
          const cls = i === pos ? "cur" : !x.answer ? "" : sameSet(x.answer, x.correct) ? "ok" : "bad";
          return (
            <button key={i} className={`chip ${cls}`} aria-current={i === pos ? "step" : undefined} aria-label={t("question", { n: i + 1 })} onClick={() => setPos(i)}>
              {i + 1}
            </button>
          );
        })}
      </nav>

      <main className="screen-body" style={{ paddingTop: 12 }}>
        <section className="pl-card" key={pos}>
          <span className="pl-badge">
            {review && q.quiz_title && !quizId ? q.quiz_title : t("question", { n: pos + 1 })}
          </span>
          <h2 className="q-text">{q.question}</h2>
          {q.has_image && <QImage path={review && q.quiz_id && q.q_key
            ? `/mistake-image/${encodeURIComponent(q.quiz_id)}/${encodeURIComponent(q.q_key)}`
            : `/image/${encodeURIComponent(quizId || "")}/${q.idx}`} />}
          {q.multiple && !answered && <p className="pl-hint">☑️ {t("pickSeveral")}</p>}
        </section>

        <div role={q.multiple ? "group" : "radiogroup"} className="pl-opts">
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
                {cls === "ok" && <span className="mark" aria-hidden="true">✓</span>}
                {cls === "bad" && <span className="mark" aria-hidden="true">✗</span>}
              </button>
            );
          })}
        </div>

        {answered && (
          <div className={`explain ${verdict ? "" : "bad"}`}>
            <div className="ex-head">
              <span className="ex-emoji" aria-hidden="true">{verdict ? "🎉" : "💡"}</span>
              <span>{verdict ? t("correctV") : t("wrongV", { x: (q.correct || []).map((i) => LETTERS[i]).join(", ") })}</span>
            </div>
            {q.explanation && <p className="ex-body">{q.explanation}</p>}
          </div>
        )}
      </main>

      <footer className="screen-foot pl-foot">
        {q.multiple && !answered ? (
          <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={!picked.length || busy} onClick={() => submit(picked)}>{t("check")}</button>
        ) : (
          <>
            {!isLast && <button className="btn btn-secondary btn-lg" onClick={finish} disabled={busy}>{t("finish")}</button>}
            <button className="btn btn-primary btn-lg" style={{ flex: 1 }} disabled={busy}
              onClick={() => (isLast ? finish() : setPos(pos + 1))}>
              {isLast ? <>🏁 {t("finish")}</> : <>{t("nextQuestion")}<Icon name="chevron" size={18} /></>}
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
  return <img className="pl-img" src={src} alt=""
    onContextMenu={(e) => e.preventDefault()} draggable={false} />;
}
