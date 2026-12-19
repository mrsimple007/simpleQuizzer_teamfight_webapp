import { useEffect, useState } from "react";
import { api, ApiError, imageUrl, type Flashcard } from "../api";
import { t, shortDate } from "../i18n";
import { go } from "../router";
import { haptic } from "../tg";
import { Icon, Spinner } from "../ui";

/** 🃏 Kartochkalar: no quiz -> pick one of yours; with a quiz -> the deck. */
export default function Flashcards({ quizId }: { quizId?: string }) {
  return quizId ? <Deck quizId={quizId} /> : <Decks />;
}

type DeckInfo = { quiz_id: string; title: string; total: number; last_activity: string | null };

function Decks() {
  const [decks, setDecks] = useState<DeckInfo[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => {
    setErr(null);
    api.decks().then((d) => setDecks(d.decks)).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);
  return (
    <div className="page stagger">
      <header style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <h1 className="h1">🃏 {t("cards")}</h1>
        <span className="dim">{t("cardsSub")}</span>
      </header>
      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!decks && !err && <div className="empty"><Spinner /></div>}
      {decks && decks.length === 0 && (
        <div className="empty">
          <span style={{ fontSize: 48 }} aria-hidden="true">🃏</span>
          <p style={{ maxWidth: 320 }}>{t("cardsEmpty")}</p>
          <button className="btn btn-primary" style={{ marginTop: 8 }} onClick={() => go({ name: "create" })}>{t("emptyAction")}</button>
        </div>
      )}
      {decks && decks.length > 0 && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="section-title"><h2>{t("cardsPick")}</h2></div>
          {decks.map((d) => (
            <button key={d.quiz_id} className="row-link" onClick={() => go({ name: "cards", quizId: d.quiz_id })}>
              <span className="badge blue"><Icon name="cards" /></span>
              <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                <span className="ellipsis" style={{ fontWeight: 900 }}>{d.title}</span>
                <span className="label">{t("cardsReady", { n: d.total })}{d.last_activity ? " · " + shortDate(d.last_activity) : ""}</span>
              </span>
              <span className="muted"><Icon name="chevron" /></span>
            </button>
          ))}
        </section>
      )}
    </div>
  );
}

function Deck({ quizId }: { quizId: string }) {
  const [title, setTitle] = useState("");
  const [all, setAll] = useState<Flashcard[] | null>(null);
  const [queue, setQueue] = useState<Flashcard[]>([]);
  const [known, setKnown] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.flashcards(quizId).then((d) => {
      setTitle(d.title);
      setAll(d.cards);
      setQueue(d.cards);
    }).catch((e: ApiError) => setErr(e.status === 403 ? t("cardsLocked") : e.status === 0 ? t("offline") : t("loadError")));
  }, [quizId]);

  const card = queue[0];
  const answer = (knowIt: boolean) => {
    if (!card) return;
    knowIt ? haptic.ok() : haptic.select();
    setFlipped(false);
    // the card turns back first, then the next one comes (no peek at its answer)
    window.setTimeout(() => {
      setQueue((q) => (knowIt ? q.slice(1) : [...q.slice(1), q[0]]));   // unknown: back at the end
      if (knowIt) setKnown((k) => k + 1);
    }, flipped ? 180 : 0);
  };
  const restart = () => {
    if (!all) return;
    setQueue(all);
    setKnown(0);
    setFlipped(false);
  };

  if (err) {
    return (
      <div className="page">
        <div className="empty" style={{ minHeight: "60vh", justifyContent: "center" }}>
          <span style={{ fontSize: 48 }} aria-hidden="true">🔒</span>
          <p className="h2">{err}</p>
          <button className="btn btn-primary" onClick={() => go({ name: "quiz", id: quizId })}>{t("continue")}</button>
        </div>
      </div>
    );
  }
  if (!all) return <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}><Spinner /></div>;

  const total = all.length;
  const pct = total ? Math.round((known / total) * 100) : 0;

  return (
    <div className="page">
      <div className="fc-top">
        <span className="ellipsis" style={{ fontWeight: 900, maxWidth: "55%" }}>{title}</span>
        <div className="bar"><i style={{ width: pct + "%", background: "var(--green)" }} /></div>
        <span className="num dim" style={{ fontSize: 13 }}>{known}/{total}</span>
      </div>

      {!card ? (
        <div className="empty" style={{ minHeight: "50vh", justifyContent: "center" }}>
          <span style={{ fontSize: 64 }} aria-hidden="true">🎉</span>
          <p className="h1">{t("cardsDone")}</p>
          <p className="dim">{t("cardsDoneSub", { n: total })}</p>
          <div style={{ display: "flex", gap: 10, marginTop: 8 }}>
            <button className="btn btn-secondary" onClick={restart}><Icon name="rotate" />{t("restart")}</button>
            <button className="btn btn-primary" onClick={() => go({ name: "cards" })}>{t("cards")}</button>
          </div>
        </div>
      ) : (
        <>
          <span className="label" style={{ textAlign: "center" }}>{t("cardsLeft", { n: queue.length })}</span>
          <div className="fc-wrap">
            <button className={`fc ${flipped ? "flipped" : ""}`} onClick={() => { haptic.tap(); setFlipped((f) => !f); }}
              aria-label={flipped ? t("answerLabel") : t("tapToFlip")}>
              <div className="fc-face fc-front" aria-hidden={flipped}>
                {card.has_image && <CardImage quizId={quizId} idx={card.idx} />}
                <span className="q">{card.question}</span>
                <span className="hint"><Icon name="rotate" size={14} />{t("tapToFlip")}</span>
              </div>
              <div className="fc-face fc-back" aria-hidden={!flipped}>
                <span className="lbl">{t("answerLabel")}</span>
                {card.answers.map((a, i) => <span key={i} className="a">{a}</span>)}
                {card.explanation && <span className="ex">{card.explanation}</span>}
              </div>
            </button>
          </div>
          <div className="fc-actions">
            <button className="btn btn-lg btn-coral" onClick={() => answer(false)}><Icon name="rotate" />{t("again")}</button>
            <button className="btn btn-lg btn-green" onClick={() => answer(true)}><Icon name="check" />{t("know")}</button>
          </div>
        </>
      )}
    </div>
  );
}

function CardImage({ quizId, idx }: { quizId: string; idx: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    imageUrl(`/image/${encodeURIComponent(quizId)}/${idx}`).then((u) => { url = u; setSrc(u); }).catch(() => {});
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [quizId, idx]);
  return src ? <img src={src} alt="" /> : null;
}
