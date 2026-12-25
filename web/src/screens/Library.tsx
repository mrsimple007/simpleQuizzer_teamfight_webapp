import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type Library as Lib, type LibraryTest, type Me, type Quiz, type Streak } from "../api";
import { t, money, shortDate, greeting } from "../i18n";
import { go } from "../router";
import { startDuel } from "../duel";
import { Icon } from "../ui";
import { GameAvatar, GameBar, GiftSheet, initial, useAutoGift, useGame } from "../game";
import { myPhoto } from "../tg";

type Tab = "tests" | "cols" | "miss";

export default function Library({ me }: { me: Me }) {
  const [lib, setLib] = useState<Lib | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab | null>(null);   // null: To'plamlar if there are any
  const [q, setQ] = useState("");
  const [streak, setStreak] = useState<Streak | null>(null);
  const g = useGame();                        // null: game switched off on the server
  const [giftOpen, openGift, closeGift] = useAutoGift(g);

  const activeTab: Tab = tab ?? (lib && lib.collections.length ? "cols" : "tests");

  const load = () => {
    setErr(null);
    api.library().then(setLib).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);
  useEffect(() => {   // the game state already carries the streak
    if (g === null) api.profile().then((p) => setStreak(p.streak)).catch(() => {});
  }, [g === null]);

  const needle = q.trim().toLocaleLowerCase();
  const match = (title: string) => !needle || title.toLocaleLowerCase().includes(needle);
  const tests = useMemo(() => (lib?.tests || []).filter((x) => match(x.title)), [lib, needle]);
  const cols = useMemo(() => (lib?.collections || []).filter((x) => match(x.title)), [lib, needle]);
  const miss = useMemo(() => (lib?.tests || []).filter((x) => x.mistakes > 0 && match(x.title)), [lib, needle]);

  return (
    <div className="page stagger">
      <header className="hello">
        {g ? (
          <button className="gav-btn" onClick={() => go({ name: "profile" })} aria-label={t("profile")}>
            <GameAvatar letter={initial(me.first_name)} level={g.level} into={g.into} need={g.need} frame={g.frame} photo={myPhoto()} uni={g.uni} place={g.place} uniPlace={g.uni_place} />
          </button>
        ) : (
          <span className="avatar" aria-hidden="true">{initial(me.first_name)}</span>
        )}
        <div className="hello-text">
          <span className="hello-hi">{greeting()} 👋</span>
          <h1 className="hello-name ellipsis">{me.first_name || t("library")}</h1>
        </div>
        <span className="hello-side">
          {!g && streak && (
            <button className={`streak-pill num ${streak.today ? "" : "cold"}`} onClick={() => go({ name: "profile" })}
              aria-label={`${t("streak")}: ${t("streakDays", { n: streak.current })}`}>🔥 {streak.current}</button>
          )}
          <span className="balance num">{money(me.balance_uzs)}</span>
        </span>
      </header>

      {g && <GameBar g={g} onOpen={() => go({ name: "profile" })} onGift={openGift} />}
      {g && giftOpen && <GiftSheet g={g} onClose={closeGift} />}

      {g?.phase2 && (
        <div className="p2-home">
          <button className="hero-tile honey p2-daily" onClick={() => go({ name: "daily" })}>
            <span style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start", maxWidth: "66%" }}>
              <span className="tag">{t("gDailyTag")}</span>
              <span>
                <span className="t" style={{ display: "block" }}>{t("gDaily")}</span>
                <span className="s" style={{ display: "block" }}>{t("gDailySub")}</span>
              </span>
            </span>
            <span className="art" aria-hidden="true">🗓️</span>
          </button>
          <button className="otm-banner ud-banner" onClick={() => go({ name: "uniduel" })}>
            <span className="e" aria-hidden="true">⚔️</span>
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
              <b className="ellipsis">{t("homeDuel")}</b>
              <span className="ellipsis">{t("homeDuelSub")}</span>
            </span>
            <Icon name="chevron" />
          </button>
          <button className="otm-banner" onClick={() => go({ name: "rating", tab: "otm" })}>
            <span className="e" aria-hidden="true">🏛</span>
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
              <b className="ellipsis">{t("gOtmTitle")}</b>
              <span className="ellipsis">{g.university_id ? t("gOtmBannerMine", { n: g.ball_today || 0, cap: g.ball_cap || 500 }) : t("gOtmPickSub")}</span>
            </span>
            <Icon name="chevron" />
          </button>
        </div>
      )}

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}

      {!lib && !err && <Skeleton />}

      {lib && lib.continue && <ContinueCard test={lib.continue} />}

      <div className="tiles">
        <button className="hero-tile wide" onClick={() => go({ name: "avtotest", lang: me.language === "ru" ? "ru" : "uz" })}>
          <span style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start", maxWidth: "62%" }}>
            <span className="tag">{t("free")}</span>
            <span>
              <span className="t" style={{ display: "block" }}>{t("avtotest")}</span>
              <span className="s" style={{ display: "block" }}>{t("avtShort")}</span>
            </span>
          </span>
          <span className="art" aria-hidden="true">🚗</span>
        </button>

        <button className="hero-tile wide att-tile" onClick={() => go({ name: "att" })}>
          <span style={{ display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start", maxWidth: "66%" }}>
            <span className="tag">{t("attFreeFirst")}</span>
            <span>
              <span className="t" style={{ display: "block" }}>{t("attTile")}</span>
              <span className="s" style={{ display: "block" }}>{t("attTileSub")}</span>
            </span>
          </span>
          <span className="art" aria-hidden="true">🎓</span>
        </button>

        <button className="hero-tile green" onClick={() => go({ name: "new", kind: "file" })}>
          <span className="circle"><Icon name="upload" /></span>
          <span><span className="t" style={{ display: "block" }}>{t("fromFile")}</span><span className="s" style={{ display: "block" }}>{t("tileFileSub")}</span></span>
        </button>
        <button className="hero-tile slate" onClick={() => go({ name: "battle" })}>
          <span className="circle"><Icon name="users" /></span>
          <span><span className="t" style={{ display: "block" }}>{t("groupTest")}</span><span className="s" style={{ display: "block" }}>{t("tileGroupSub")}</span></span>
        </button>

        <button className="mini-tile" onClick={() => go({ name: "new", kind: "topic" })}>
          <span className="badge purple"><Icon name="chat" /></span>{t("byTopic")}
        </button>
        <button className="mini-tile" onClick={() => go({ name: "mistakes" })}>
          <span className="badge coral"><Icon name="rotate" /></span>{t("mistakes")}
          {lib && lib.mistakes_total > 0 && <span className="count">{lib.mistakes_total}</span>}
        </button>
        <button className="mini-tile" onClick={() => go({ name: "cards" })}>
          <span className="badge blue"><Icon name="cards" /></span>{t("cards")}
        </button>
        <button className="mini-tile" onClick={() => go({ name: "rating" })}>
          <span className="badge honey"><Icon name="trophy" /></span>{t("rating")}
        </button>
      </div>

      {lib && (
        <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="section-title">
            <h2>{t("library")}</h2>
            <span className="label">{t("testsN", { n: lib.tests.length })}</span>
          </div>
          <div className="lib-seg" role="tablist">
            {([["cols", t("collections"), lib.collections.length], ["tests", t("tests"), lib.tests.length], ["miss", t("mistakes"), lib.mistakes_total]] as const).map(([id, label, n]) => (
              <button key={id} role="tab" aria-selected={activeTab === id} onClick={() => setTab(id)}>
                {label}<span className="n num">{n}</span>
              </button>
            ))}
          </div>

          {lib.tests.length + lib.collections.length > 6 && (
            <label className="lib-search">
              <span className="muted"><Icon name="search" size={18} /></span>
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} aria-label={t("search")} />
              {q && <button type="button" className="clear" aria-label={t("close")} onClick={() => setQ("")}><Icon name="x" size={14} /></button>}
            </label>
          )}

          <div className="lib-list">
            {activeTab === "tests" && (tests.length ? tests.map((x) => <TestRow key={x.quiz_id} test={x} me={me} />) : <Empty searching={!!needle} />)}
            {activeTab === "cols" && (cols.length ? cols.map((c) => (
              <button key={c.id} className="lib-row" onClick={() => go({ name: "col", id: c.id })}>
                <Cover title={c.title} fallback="📚" />
                <span className="body">
                  <span className="ttl ellipsis">{c.title}</span>
                  <span className="meta">
                    <span>{t("questionsN", { n: c.total })}</span><span>{c.topics ? t("topicsN", { n: c.topics }) : t("partsN", { n: c.parts.length })}</span>
                    {c.mine === false && <span className="col-shared">{t("colShared")}</span>}
                  </span>
                </span>
                <span className="chev" aria-hidden="true"><Icon name="chevron" /></span>
              </button>
            )) : <Empty searching={!!needle} />)}
            {activeTab === "miss" && (miss.length ? miss.map((x) => (
              <button key={x.quiz_id} className="lib-row" onClick={() => go({ name: "mistakes", quizId: x.quiz_id })}>
                <span className="cover miss" aria-hidden="true"><b className="num">{x.mistakes}</b></span>
                <span className="body">
                  <span className="ttl ellipsis">{x.title}</span>
                  <span className="meta"><span className="bad">{t("mistakesN", { n: x.mistakes })}</span><span>{t("questionsN", { n: x.total })}</span></span>
                </span>
                <span className="go-pill" aria-label={t("review")}><Icon name="rotate" /></span>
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
    <section className="cont-card" aria-label={t("continue")}>
      <div className="cont-top">
        <Cover title={test.title} fallback="📘" />
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
          <span className="cont-label"><span className="dot" aria-hidden="true" />{t("continue")}</span>
          <span className="cont-title">{test.title}</span>
        </div>
        <span className="cont-pct num">{pct}%</span>
      </div>
      {chips.length > 0 && (
        <div className="cont-chips" aria-hidden="true">
          {chips.map((c) => <span key={c.n} className={`chip sm ${c.cls}`}>{c.n}</span>)}
        </div>
      )}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div className="bar"><i style={{ width: pct + "%" }} /></div>
        <div className="cont-meta">
          <span><b className="num">{test.answered}</b> / <span className="num">{test.total}</span> {t("answeredShort")}</span>
          {test.wrong > 0 && <span className="bad">{t("mistakesN", { n: test.wrong })}</span>}
        </div>
      </div>
      <button className="btn btn-primary btn-lg btn-block" onClick={() => go({ name: "quiz", id: test.quiz_id })}>
        <Icon name="play" />{t("continue")}
      </button>
    </section>
  );
}

function TestRow({ test, me }: { test: LibraryTest; me: Me }) {
  const pct = test.total ? Math.min(100, Math.round((test.answered / test.total) * 100)) : 0;
  const done = !!test.finished_at || pct === 100;
  return (
    <div className="lib-duo">
    <button className="lib-row" onClick={() => go({ name: "quiz", id: test.quiz_id })}>
      <Cover title={test.title} fallback="📘" />
      <span className="body">
        <span className="ttl ellipsis">{test.title}</span>
        <span className="meta">
          <span>{t("questionsN", { n: test.total })}</span>
          <span>{shortDate(test.last_activity)}</span>
          {test.mistakes > 0 && <span className="bad">{t("mistakesN", { n: test.mistakes })}</span>}
        </span>
      </span>
      {done ? (
        <span className="mini-ring done" aria-label="100%"><Icon name="check" size={18} /></span>
      ) : (
        <span className={`mini-ring ${pct ? "" : "zero"}`} style={{ ["--p" as string]: pct }} aria-label={`${pct}%`}><b className="num">{pct}</b></span>
      )}
    </button>
    {test.total > 0 && (
      <button className="duel-mini press" aria-label={t("duelOn", { title: test.title })} title={t("duelCta")}
        onClick={() => startDuel(test.quiz_id, me)}><span aria-hidden="true">⚔️</span></button>
    )}
    </div>
  );
}

// A coloured cover for a quiz: an emoji for the subject when the title names one, else the first letter.
const SUBJECTS: [RegExp, string][] = [
  [/avtotest|prava|bilet|йўл|пдд|билет/i, "🚗"],
  [/biolog|anatom|hujayra|биолог|анатом|клетк/i, "🧬"],
  [/kimyo|химия|chemi/i, "⚗️"],
  [/fizik|физик|physic/i, "⚛️"],
  [/matemat|algebra|geometr|математ|алгебр|геометр|math/i, "📐"],
  [/ingliz|english|англ/i, "🇬🇧"],
  [/rus til|русск|russian/i, "🇷🇺"],
  [/nemis|german|deutsch|немец/i, "🇩🇪"],
  [/ona til|adabiyot|литератур|literat/i, "📖"],
  [/tarix|истори|histor/i, "🏛️"],
  [/geograf|географ/i, "🌍"],
  [/informat|dastur|python|java|информат|программ|program|it\b/i, "💻"],
  [/huquq|право|law/i, "⚖️"],
  [/tibbiyot|medic|медиц|hamshira/i, "🩺"],
  [/iqtisod|эконом|econom|marketing|маркет/i, "📈"],
];
const HUES = ["blue", "green", "purple", "coral", "honey", "teal"];

export function Cover({ title, fallback }: { title: string; fallback: string }) {
  const hit = SUBJECTS.find(([re]) => re.test(title));
  let h = 0;
  for (let i = 0; i < title.length; i++) h = (h * 31 + title.charCodeAt(i)) >>> 0;
  const letter = (title.trim()[0] || fallback).toUpperCase();
  return (
    <span className={`cover ${HUES[h % HUES.length]}`} aria-hidden="true">
      {hit ? <span className="e">{hit[1]}</span> : <b>{letter}</b>}
    </span>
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
      <div className="skel" style={{ height: 220, borderRadius: 26 }} />
      <div className="skel" style={{ height: 48, borderRadius: 16 }} />
      {[0, 1, 2, 3].map((i) => <div key={i} className="skel" style={{ height: 72, borderRadius: 20 }} />)}
    </div>
  );
}

export function sameSet(a?: number[], b?: number[]): boolean {
  if (!a || !b || a.length !== b.length) return false;
  const s = new Set(a);
  return b.every((x) => s.has(x));
}
