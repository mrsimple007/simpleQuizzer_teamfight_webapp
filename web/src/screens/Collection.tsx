import { useEffect, useState } from "react";
import { api, ApiError, type CollectionPart, type CollectionView } from "../api";
import { placeLabel, topicName } from "../topics";
import { t } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, haptic, openTelegram } from "../tg";
import { Icon, Spinner } from "../ui";
import { Cover } from "./Library";

/** 📚 A collection (a split quiz's parts under one link): my progress over every part, the part
 *  to go on with, and each part. Opened from the library, or from the bot's col_<id> card
 *  ("📱 Ilovada ochish", /app/?s=c_<id>). Parts play in the usual player; its result screen
 *  offers the next part. */
export default function CollectionScreen({ id }: { id: string }) {
  const [col, setCol] = useState<CollectionView | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = () => {
    setErr(null);
    api.collection(id).then(setCol)
      .catch((e: ApiError) => setErr(e.status === 404 ? t("notFound") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, [id]);

  const open = (quizId: string) => {
    haptic.select();
    go({ name: "quiz", id: quizId });
  };
  const share = () => {
    if (!col) return;
    const link = `https://t.me/${BOT_USERNAME}?start=col_${col.id}`;
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(col.topics
      ? t("colShareTopics", { title: col.title, q: col.total, n: col.topics }) : t("colShareText", { title: col.title }))}`);
  };

  const head = (
    <header className="pl-head">
      <button className="pl-btn" aria-label={t("close")} onClick={() => go({ name: "library" }, true)}><Icon name="x" /></button>
      <div className="pl-title"><span className="ellipsis">{t("collection")}</span></div>
      {col ? <button className="pl-btn" aria-label={t("share")} onClick={share}><Icon name="send" /></button>
        : <span style={{ width: 44, flexShrink: 0 }} aria-hidden="true" />}
    </header>
  );

  if (err) {
    return (
      <div className="screen">
        {head}
        <div className="empty" style={{ minHeight: "60vh", justifyContent: "center" }}>
          <Icon name="alert" size={24} />
          <p className="h2">{err}</p>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      </div>
    );
  }
  if (!col) return <div className="screen">{head}<div className="empty" style={{ minHeight: "60vh", justifyContent: "center" }}><Spinner /></div></div>;

  const n = col.parts.length;
  const pct = n ? Math.round((col.done / n) * 100) : 0;
  const next = col.parts.find((x) => x.quiz_id === col.next) || null;
  const allDone = n > 0 && col.done === n;

  return (
    <div className="screen">
      {head}
      <main className="screen-body stagger" style={{ paddingTop: 6 }}>
        <section className="col-hero">
          <div className="cont-top">
            <Cover title={col.title} fallback="📚" />
            <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
              <span className="cont-title">{col.title}</span>
              <span className="col-sub">{col.topics ? t("topicsN", { n: col.topics }) : t("partsN", { n })} · {t("questionsN", { n: col.total })}</span>
            </div>
          </div>

          <div className="col-track" role="img" aria-label={t("colProgress", { done: col.done, n })}>
            {col.parts.map((p) => <i key={p.quiz_id} className={p.done ? "ok" : p.answered ? "now" : ""} />)}
          </div>
          <div className="col-stats">
            <span><b className="num">{col.done}</b>/{n} {t("colPartsDone")}</span>
            {col.avg !== null && <span className="col-avg num">{t("colAvg", { p: col.avg })}</span>}
            <span className="num">{pct}%</span>
          </div>

          {allDone ? (
            <p className="col-done">🎉 {t("colAllDone")}</p>
          ) : next && (
            <button className="btn btn-primary btn-lg btn-block" onClick={() => open(next.quiz_id)}>
              <Icon name="play" size={18} />
              {col.topics ? <span className="ellipsis">{t(next.answered ? "colContinueX" : col.done ? "colNextX" : "colStartX", { x: placeLabel(next) })}</span>
                : next.answered ? t("colContinue", { n: next.n }) : col.done ? t("colNext", { n: next.n }) : t("colStart", { n: next.n })}
            </button>
          )}
        </section>

        <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="section-title">
            <h2>{t(col.topics ? "colTopics" : "colAllParts")}</h2>
            <span className="label">{t("colPerQ", { s: col.time_per_question })}</span>
          </div>
          <div className="lib-list">
            {col.topics ? byTopic(col.parts).map((parts) => (
              <TopicRow key={parts[0].quiz_id} parts={parts} nextId={col.next} onOpen={open} />
            )) : col.parts.map((p) => <PartRow key={p.quiz_id} part={p} next={p.quiz_id === col.next} onOpen={() => open(p.quiz_id)} />)}
          </div>
        </section>
      </main>
    </div>
  );
}

function byTopic(parts: CollectionPart[]): CollectionPart[][] {
  const out: CollectionPart[][] = [];
  for (const p of parts) (out[p.i ?? 0] ||= []).push(p);
  return out;
}

/** 📑 One topic. Several parts: a tap opens them under it (the topic to go on with is open at
 *  first). One part: a tap starts it. */
function TopicRow({ parts, nextId, onOpen }: { parts: CollectionPart[]; nextId: string | null; onOpen: (id: string) => void }) {
  const next = parts.some((p) => p.quiz_id === nextId);
  const single = parts.length === 1;
  const [shown, setShown] = useState(next && !single);
  const done = parts.filter((p) => p.done);
  const all = done.length === parts.length;
  const scored = done.filter((p) => p.best !== null);
  const avg = scored.length ? Math.round(scored.reduce((a, p) => a + (p.best || 0), 0) / scored.length) : null;
  const size = parts.reduce((a, p) => a + p.size, 0);
  const answered = parts.reduce((a, p) => a + (p.done ? p.size : p.answered), 0);
  const pct = size ? Math.min(100, Math.round((answered / size) * 100)) : 0;
  const tap = () => {
    if (single) return onOpen(parts[0].quiz_id);
    haptic.select();
    setShown(!shown);
  };
  return (
    <>
      <button className={`lib-row col-part ${all ? "done" : ""} ${next ? "next" : ""} ${shown ? "open" : ""}`} onClick={tap}
        aria-expanded={single ? undefined : shown}>
        <span className="col-num num" aria-hidden="true">{(parts[0].i ?? 0) + 1}</span>
        <span className="body">
          <span className="ttl topic-ttl">{topicName(parts[0].topic)}</span>
          <span className="meta">
            {size > 0 && <span>{t("questionsN", { n: size })}</span>}
            {!single && <span>{done.length ? `${done.length}/` : ""}{t("partsN", { n: parts.length })}</span>}
          </span>
        </span>
        {all ? <span className="col-best num">{avg !== null ? `${avg}%` : <Icon name="check" size={18} />}</span>
          : answered > 0 && <span className="mini-ring" style={{ ["--p" as string]: pct }} aria-label={`${pct}%`}><b className="num">{pct}</b></span>}
        {(!single || (!all && !answered)) && <span className="chev" aria-hidden="true"><Icon name="chevron" /></span>}
      </button>
      {shown && (
        <div className="topic-parts">
          {parts.map((p) => <PartRow key={p.quiz_id} part={p} next={p.quiz_id === nextId} onOpen={() => onOpen(p.quiz_id)} />)}
        </div>
      )}
    </>
  );
}

function PartRow({ part: p, next, onOpen }: { part: CollectionPart; next: boolean; onOpen: () => void }) {
  const pct = p.size ? Math.min(100, Math.round((p.answered / p.size) * 100)) : 0;
  return (
    <button className={`lib-row col-part ${p.done ? "done" : ""} ${next ? "next" : ""}`} onClick={onOpen}>
      <span className="col-num num" aria-hidden="true">{p.tn ?? p.n}</span>
      <span className="body">
        <span className="ttl ellipsis">{t("partN", { n: p.tn ?? p.n })}</span>
        <span className="meta">
          {p.from !== null && p.to !== null && <span className="num">{t("colRange", { a: p.from, b: p.to })}</span>}
          {p.size > 0 && <span>{t("questionsN", { n: p.size })}</span>}
          {next && !p.done && <span className="col-here">{p.answered ? t("colHere") : t("colUp")}</span>}
        </span>
      </span>
      {p.done ? (
        <span className="col-best num">{p.best !== null ? `${p.best}%` : <Icon name="check" size={18} />}</span>
      ) : p.answered ? (
        <span className="mini-ring" style={{ ["--p" as string]: pct }} aria-label={`${pct}%`}><b className="num">{pct}</b></span>
      ) : (
        <span className="chev" aria-hidden="true"><Icon name="chevron" /></span>
      )}
    </button>
  );
}
