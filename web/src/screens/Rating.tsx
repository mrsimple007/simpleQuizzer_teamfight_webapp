// 🏆 The Reyting tab: everything ranked in one place.
//   🏛 OTMlar      the weekly university board (phase 2)
//   👥 O'yinchilar this week's players by ball (2026-12-28; correct answers before), with the
//                  monthly certificate race and the weekly top 3 prize on top
//   🎓 Mening OTMim my university's students by ball (phase 2)
// With phase 2 off only the players board is shown. A hero on top counts down to the end
// of the week (Monday 00:00 Tashkent) and three tiles show my places at a glance; a tile
// opens its segment (today's ball is shown, not a link). Names are first names only, user ids never reach the page.
// Styles: .rt-* in styles.css (the boards reuse .otm-* and .lb-*).
import { useEffect, useState, type CSSProperties } from "react";
import { api, ApiError, type LeaderRow, type Me, type Otm as OtmData, type OtmPage, type PlayersMonth } from "../api";
import { t, money, type TKey } from "../i18n";
import { go, href, type RatingTab } from "../router";
import { Icon, Spinner } from "../ui";
import { CountUp, GameAvatar, MoveChip, NameEmoji, PlayerSheet, boardStill, initial, reloadGame, patchGame, shownName, useGame } from "../game";
import { DuelCard } from "../DuelCard";
import { OtmInvite, OtmPanel, PickCta, StudentList, UniMark, UniPicker, weekRange } from "./Otm";

const MEDALS = ["🥇", "🥈", "🥉"];
const TASHKENT = "+05:00";
const WEEK_MS = 7 * 24 * 3600 * 1000;

/** Monday the week started (yyyy-mm-dd, Tashkent) → when it ends. */
export function weekEnd(weekStart: string): number {
  return Date.parse(`${weekStart}T00:00:00${TASHKENT}`) + WEEK_MS;
}

/** Days, hours and minutes left, never below zero. */
export function left(end: number, now: number): { d: number; h: number; m: number } {
  const ms = Math.max(0, end - now);
  const mins = Math.floor(ms / 60000);
  return { d: Math.floor(mins / 1440), h: Math.floor((mins % 1440) / 60), m: mins % 60 };
}

/** Monday of the current week in Tashkent, for the moment before the boards have loaded. */
function thisMonday(): string {
  const now = new Date(Date.now() + 5 * 3600 * 1000);          // Tashkent wall clock in UTC fields
  const back = (now.getUTCDay() + 6) % 7;
  now.setUTCDate(now.getUTCDate() - back);
  return now.toISOString().slice(0, 10);
}

export default function Rating({ me, tab, join, req, openPicker }: { me: Me; tab?: RatingTab; join?: number; req?: boolean; openPicker?: boolean }) {
  const g = useGame();
  const p2 = g?.phase2 === true;
  const [seg, setSeg] = useState<RatingTab | undefined>(tab);
  const [board, setBoard] = useState<LeaderRow[] | null>(null);
  const [month, setMonth] = useState<PlayersMonth | null>(null);
  const [weekStart, setWeekStart] = useState<string>(thisMonday());
  const [otm, setOtm] = useState<OtmData | null>(null);
  const [otmErr, setOtmErr] = useState<string | null>(null);

  const loadBoard = () => {
    api.leaderboard().then((b) => { setBoard(b.rows); setMonth(b.month ?? null); if (b.week_start) setWeekStart(b.week_start); }).catch(() => setBoard([]));
  };
  const loadOtm = () => {
    setOtmErr(null);
    api.otm().then((o) => { setOtm(o); if (o.week_start) setWeekStart(o.week_start); })
      .catch((e: ApiError) => setOtmErr(e.status === 404 ? t("gOtmOff") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(loadBoard, []);
  useEffect(() => { api.seen("rating").catch(() => {}); }, []);
  useEffect(() => { if (p2) loadOtm(); }, [p2]);

  // No segment in the link: universities first when they exist, otherwise players.
  const active: RatingTab = !p2 ? "players" : seg ?? "players";     // players first; OTMs one tap away
  const pick = (s: RatingTab) => {
    setSeg(s);
    history.replaceState(null, "", href({ name: "rating", tab: s }));   // no hashchange: keeps the scroll
  };

  const myRow = board?.find((r) => r.is_me) ?? null;

  return (
    <div className="page rt stagger">
      <Hero weekStart={weekStart} />

      <div className={`rt-tiles ${p2 ? "" : "one"}`}>
        <Tile e="👥" k="rtMyPlace" v={myRow ? `#${myRow.rank}` : "—"} sub={myRow ? scoreText(myRow) : t("rtNotRanked")}
          on={active === "players"} onClick={p2 ? () => pick("players") : undefined} />
        {p2 && (
          <>
            <Tile e="🏛" k="rtOtmPlace" v={otm?.mine?.rank ? `#${otm.mine.rank}` : "—"}
              sub={otm?.mine ? (otm.mine.short || otm.mine.name) : t("rtNoUni")} on={active === "otm"} onClick={() => pick("otm")} />
            <Tile e="⚡" k="rtBallToday" v={money(otm?.ball_today ?? g?.ball_today ?? 0)}
              sub={`/ ${money(otm?.ball_cap ?? g?.ball_cap ?? 500)}`} on={false} />
          </>
        )}
      </div>

      {p2 && (
        <div className="rt-seg" role="tablist" aria-label={t("rating")}>
          {([["players", "👥", "rtSegPlayers"], ["otm", "🏛", "rtSegOtm"], ["uni", "🎓", "rtSegUni"]] as [RatingTab, string, TKey][]).map(([k, e, l]) => (
            <button key={k} role="tab" aria-selected={active === k} className={active === k ? "on" : ""} onClick={() => pick(k)}>
              <i aria-hidden="true">{e}</i><span>{t(l)}</span>
            </button>
          ))}
        </div>
      )}

      {g === undefined && <div className="empty"><Spinner /></div>}

      {g !== undefined && active === "players" && <Players board={board} me={me} month={month} onStale={loadBoard} />}

      {g !== undefined && active !== "players" && (
        <>
          {otmErr && (
            <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span style={{ flex: 1 }} className="dim">{otmErr}</span>
              <button className="btn btn-secondary" onClick={loadOtm}>{t("retry")}</button>
            </div>
          )}
          {!otm && !otmErr && <div className="empty"><Spinner /></div>}
          {otm && active === "otm" && <div className="rt-panel" key="otm"><OtmPanel data={otm} onChanged={loadOtm} join={join} req={req} openPicker={openPicker} /></div>}
          {otm && active === "uni" && <div className="rt-panel" key="uni"><MyUni data={otm} onChanged={loadOtm} /></div>}
        </>
      )}
    </div>
  );
}

// ── the hero: title, week and a live countdown ──

function Hero({ weekStart }: { weekStart: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, []);
  const l = left(weekEnd(weekStart), now);
  return (
    <header className="rt-hero">
      <span className="rt-rays" aria-hidden="true" />
      <div className="rt-hero-top">
        <span className="rt-cup" aria-hidden="true">🏆</span>
        <div style={{ minWidth: 0 }}>
          <h1>{t("rating")}</h1>
          <p className="num">{weekRange(weekStart)}</p>
        </div>
      </div>
      <div className="rt-clock" aria-label={t("rtEndsIn", { d: l.d, h: l.h, m: l.m })}>
        <span className="k">{t("rtEnds")}</span>
        <span className="rt-digits" aria-hidden="true">
          <span><b className="num">{l.d}</b><i>{t("rtD")}</i></span>
          <span><b className="num">{String(l.h).padStart(2, "0")}</b><i>{t("rtH")}</i></span>
          <span><b className="num">{String(l.m).padStart(2, "0")}</b><i>{t("rtM")}</i></span>
        </span>
      </div>
    </header>
  );
}

function Tile({ e, k, v, sub, on, onClick }: { e: string; k: TKey; v: string; sub: string; on: boolean; onClick?: () => void }) {
  const inner = (
    <>
      <span className="k"><i aria-hidden="true">{e}</i>{t(k)}</span>
      <b className="v num">{v}</b>
      <span className="s ellipsis">{sub}</span>
    </>
  );
  return onClick
    ? <button className={`rt-tile ${on ? "on" : ""}`} onClick={onClick}>{inner}</button>
    : <div className="rt-tile">{inner}</div>;
}

// ── 👥 players this week ──

/** The board's number: ball since 2026-12-28 (correct answers from a plain board without the game). */
const scoreOf = (r: LeaderRow) => r.ball ?? r.correct;
const scoreText = (r: LeaderRow) => r.ball != null ? t("ballN", { n: money(r.ball) }) : t("correctN", { n: r.correct });

function Players({ board, me, month, onStale }: { board: LeaderRow[] | null; me: Me; month: PlayersMonth | null; onStale: () => void }) {
  const [card, setCard] = useState<{ pos: number; name: string } | null>(null);
  const [photos, setPhotos] = useState<Record<string, string>>({});
  useEffect(() => {                                   // 🖼 photos come after the board, never block it
    if (board?.some((r) => r.pos != null)) api.boardAvatars().then((r) => setPhotos(r.items || {})).catch(() => {});
  }, [board]);
  if (board === null) return <div className="empty"><Spinner /></div>;
  if (board.length === 0) return <div className="rt-panel">{month && <MonthCard m={month} />}<div className="rt-empty"><span aria-hidden="true">👥</span><p>{t("lbEmpty")}</p></div><DuelCard /></div>;

  // Ties can put two people on one place: the podium takes the first three rows ranked 1–3.
  const top = board.filter((r) => r.rank <= 3).slice(0, 3);
  const rest = board.slice(top.length);
  const byBall = board.some((r) => r.ball != null);
  const around = t(byBall ? "ballN" : "correctN", { n: "\u0000" }).split("\u0000");     // "{n} ball" around the counting number
  const open = (r: LeaderRow) => (r.can_open && r.pos != null ? () => setCard({ pos: r.pos!, name: r.first_name }) : undefined);

  return (
    <div className="rt-panel" key="players">
      {month && <MonthCard m={month} />}
      <p className="label rt-note">{t("lbNote")}</p>
      <section className="otm-podium rt-podium" aria-label={t("gOtmTop3")}>
        {[top[1], top[0], top[2]].map((r, i) => r && (
          <PlayerStep key={i} r={r} place={[2, 1, 3][i]} onClick={open(r)} photo={r.pos != null ? photos[r.pos] : undefined} byBall={byBall} />
        ))}
      </section>
      {rest.length > 0 && (
        <div className="lb">
          {rest.map((r, i) => {
            const prev = i === 0 ? top[top.length - 1] : rest[i - 1];
            const inner = (
              <>
                <span className="r num">{r.rank}<MoveChip move={r.move} isNew={r.new} delay={rowDelay(i) + 380} /></span>
                {r.level != null
                  ? <GameAvatar letter={initial(r.first_name)} level={r.level} frame={r.frame} size={34} ring={false} photo={r.pos != null ? photos[r.pos] : undefined}
                      place={r.place} uniPlace={r.uni_place} still={boardStill(r.frame, r.rank, !!(r.place || r.uni_place))} />
                  : <span className="avatar" aria-hidden="true" style={{ width: 34, height: 34, fontSize: 15 }}>{initial(r.first_name)}</span>}
                <span className="who">
                  <span className="ellipsis">{shownName(r.first_name)}<NameEmoji id={r.emoji} />{r.is_me ? ` (${t("lbYou")})` : ""}</span>
                  {r.uni && <span className="pl-uni ellipsis">🏛 {r.uni}</span>}
                </span>
                <span className="sc num">
                  <span>{around[0]}<CountUp value={scoreOf(r)} delay={rowDelay(i)} ms={700} />{around[1]}</span>
                  {!!r.recent && <span className="rt-today" title={t("rtRecentHint", { n: r.recent })} aria-label={t("rtRecentHint", { n: r.recent })}
                    style={{ animationDelay: `${rowDelay(i) + 500}ms` }}>{t("rtRecent", { n: r.recent })}</span>}
                </span>
                {r.can_open && <span className="muted" aria-hidden="true"><Icon name="chevron" /></span>}
              </>
            );
            const fn = open(r);
            const st = { "--i": Math.min(i, 12) } as CSSProperties;
            return (
              <div key={i}>
                {prev && r.rank > prev.rank + 1 && <div className="lb-gap" aria-hidden="true">···</div>}
                {fn ? <button className={`lb-row tap in ${r.is_me ? "me" : ""}`} style={st} onClick={fn}>{inner}</button>
                  : <div className={`lb-row in ${r.is_me ? "me" : ""}`} style={st}>{inner}</div>}
              </div>
            );
          })}
        </div>
      )}
      {!board.some((r) => r.is_me) && (
        <button className="rt-cta press" onClick={() => go({ name: "library" })}>
          <span className="e" aria-hidden="true">🎯</span>
          <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
            <b>{t("rtJoin", { name: me.first_name || "" })}</b>
            <span>{t("rtJoinSub")}</span>
          </span>
          <Icon name="chevron" />
        </button>
      )}
      <DuelCard />
      {card && <PlayerSheet pos={card.pos} name={card.name} ball={byBall} onClose={() => setCard(null)} onStale={onStale} />}
    </div>
  );
}

// The steps come up 3 → 2 → 1, then the avatars land and the scores count (ms).
const STEP_AT: Record<number, number> = { 3: 0, 2: 140, 1: 280 };
/** When a list row (4th place on) starts coming in: after the podium, 40 ms apart. */
const rowDelay = (i: number) => 620 + Math.min(i, 12) * 40;

function PlayerStep({ r, place, onClick, photo, byBall }: { r: LeaderRow; place: number; onClick?: () => void; photo?: string; byBall: boolean }) {
  const letter = initial(r.first_name);
  const at = STEP_AT[place] ?? 0;
  const body = (
    <>
      <span className="who-top" style={{ animationDelay: `${at + 320}ms` }}>
        {place === 1 && <span className="rays" aria-hidden="true" />}
        {place === 1
          ? <span className="medal crown" aria-hidden="true">👑</span>
          : <span className="medal" aria-hidden="true">{MEDALS[place - 1]}</span>}
        {r.level != null
          ? <GameAvatar letter={letter} level={r.level} frame={r.frame} size={place === 1 ? 50 : 40} ring={false} photo={photo} place={r.place} uniPlace={r.uni_place} />
          : <span className="avatar" aria-hidden="true" style={{ width: 48, height: 48, fontSize: 20 }}>{letter}</span>}
      </span>
      <span className="nm ellipsis">{shownName(r.first_name)}<NameEmoji id={r.emoji} />{r.is_me ? ` (${t("lbYou")})` : ""}</span>
      {r.uni && <span className="pl-uni ellipsis">🏛 {r.uni}</span>}
      {(r.move || r.new || r.recent)
        ? <span className="rt-chips">
            <MoveChip move={r.move} isNew={r.new} delay={at + 700} />
            {!!r.recent && <span className="rt-today" title={t("rtRecentHint", { n: r.recent })} aria-label={t("rtRecentHint", { n: r.recent })}
              style={{ animationDelay: `${at + 800}ms` }}>{t("rtRecent", { n: r.recent })}</span>}
          </span>
        : null}
      <span className="block" style={{ animationDelay: `${at}ms` }}>
        <b className="num"><CountUp value={scoreOf(r)} delay={at + 260} /></b>
        <span>{t(byBall ? "gBall" : "rtCorrect")}</span>
      </span>
    </>
  );
  const cls = `otm-step p${place} pl ${r.is_me ? "me" : ""}`;
  return onClick ? <button className={cls} onClick={onClick}>{body}</button> : <div className={cls}>{body}</div>;
}

// ── 🎖 the month's race for the personal certificates + the weekly top 3 prize (owner, 2026-12-28) ──

function MonthCard({ m }: { m: PlayersMonth }) {
  const left = Math.max(0, Math.round((new Date(m.ends + "T23:59:59+05:00").getTime() - Date.now()) / 86_400_000));
  const [a, b, c] = m.week_stars;
  return (
    <section className="otm-fight pl-month" aria-label={t("plMonthTitle")}>
      <span className="cup" aria-hidden="true">🎖</span>
      <h2>{t("plMonthTitle")}</h2>
      <p>{t("plMonthText")}</p>
      {m.top.length > 0 && (
        <div className="otm-month">
          <span className="label">{t("otmMonthLeaders")}</span>
          <div className="row">
            {m.top.map((p) => (
              <span key={p.rank + p.first_name} className={`chip r${p.rank}`}>
                <i aria-hidden="true">{MEDALS[p.rank - 1] ?? `${p.rank}.`}</i>
                <b>{shownName(p.first_name)}</b>
                {p.uni && <span className="pl-uni">{p.uni}</span>}
                <span className="num">{money(p.ball)}</span>
              </span>
            ))}
          </div>
          <span className="left">{left === 0 ? t("otmMonthLastDay") : t("otmMonthLeft", { n: left })}</span>
        </div>
      )}
      <div className="otm-cert">
        <span className="seal" aria-hidden="true">🏅</span>
        <div className="body">
          <b className="title">{t("certTitle")}</b>
          {m.cert
            ? <span className={m.cert.top_gap === 0 ? "line ok" : "line"}>
                {m.cert.top_gap === 0 ? t("certTopIn") : t("certTopGap", { n: money(m.cert.top_gap) })}
              </span>
            : !m.has_uni && (
              <button className="line pl-pick" onClick={() => go({ name: "rating", tab: "otm", pick: true })}>
                {t("plPickUni")} <Icon name="chevron" />
              </button>
            )}
          {a != null && <span className="line">{t("plWeekPrize", { a, b, c })}</span>}
          <small>{t("certWhen")}</small>
        </div>
      </div>
    </section>
  );
}

// ── 🎓 my university's students ──

function MyUni({ data, onChanged }: { data: OtmData; onChanged: () => void }) {
  const [page, setPage] = useState<OtmPage | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);
  const mine = data.mine;

  const load = () => {
    if (!mine) return;
    setErr(null);
    api.otmPage(mine.id).then(setPage).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, [mine?.id]);

  if (!mine) {
    return (
      <>
        <div className="rt-empty"><span aria-hidden="true">🎓</span><p>{t("rtUniNone")}</p></div>
        <PickCta onClick={() => setPicking(true)} />
        {picking && (
          <UniPicker current={null} onClose={() => setPicking(false)}
            onSaved={(id) => { setPicking(false); patchGame({ university_id: id }); onChanged(); reloadGame(); }} />
        )}
      </>
    );
  }

  const meRow = page?.students.find((s) => s.is_me);
  return (
    <>
      <button className="rt-uni press" onClick={() => go({ name: "otmUni", id: mine.id })}>
        <UniMark u={mine} size={60} place={mine.score > 0 ? mine.rank : 0} />
        <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
          <span className="nm ellipsis">{mine.short || mine.name}</span>
          <span className="dim ellipsis" style={{ fontSize: 13 }}>{mine.name}</span>
        </span>
        <span className="muted" aria-hidden="true"><Icon name="chevron" /></span>
      </button>
      <div className="rt-trio">
        <span><b className="num">{mine.rank ? `#${mine.rank}` : "—"}</b>{t("gOtmPlace")}</span>
        <span><b className="num">{money(mine.score)}</b>{t("gBall")}</span>
        <span><b className="num">{meRow ? `#${meRow.rank}` : "—"}</b>{t("rtMeInUni")}</span>
      </div>
      <OtmInvite data={data} />
      <div className="section-title"><h2>🎓 {t("gOtmTopStudents")}</h2><span className="label">{t("gOtmStudentsN", { n: mine.members })}</span></div>
      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!page && !err && <div className="empty"><Spinner /></div>}
      {page && <StudentList id={page.id} students={page.students} onStale={load} />}
      {page && !meRow && <p className="label" style={{ textAlign: "center" }}>{t("rtMeNotYet")}</p>}
    </>
  );
}
