// 🏛 Phase 2: the weekly university (OTM) rating, shown in the Reyting tab (screens/Rating.tsx). A university's score is the ball of its
// 50 best students this week; ball comes from "Kunlik 10", Avtotest, the exam and fixed
// mistakes, at most 500 a day (the server counts all of it). A university can be changed
// once in 30 days. Styles: .otm-* in styles.css.
import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { api, ApiError, type Otm as Data, type OtmPage, type OtmRow, type OtmStudent, type UniRequest, type University } from "../api";
import { t, shortDate, money, type TKey } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, confirmDialog, haptic, openTelegram } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { BallMeter, CountUp, GameAvatar, MoveChip, NameEmoji, PlayerSheet, boardStill, initial, patchGame, reloadGame, shownName, useGame } from "../game";

const KINDS = ["Davlat", "Xususiy", "Filial", "Boshqa"] as const;
const CHANGE_DAYS = 30;
const TONES = ["blue", "green", "coral", "purple", "honey", "slate"];

/** The same university always gets the same tile colour. */
function tone(id: number): string {
  return TONES[id % TONES.length];
}

/** A university's logo tile. With `place` 1..3 (this week's top 3, score > 0) it wears the moving
 *  gold / silver / bronze ring, like the players' top 3 look (ADR 0020). */
export function UniMark({ u, size = 44, place }: { u: { id: number; short: string; name: string }; size?: number; place?: number | null }) {
  const label = (u.short || u.name).replace(/^(.{0,7}).*$/, "$1");
  const mark = (
    <span className={`uni-mark ${tone(u.id)}`} style={{ width: size, height: size, fontSize: Math.min(size * 0.3, (size * 1.2) / Math.max(label.length, 3)) }}
      aria-hidden="true">{label}</span>
  );
  if (!place || place > 3) return mark;
  return (
    <span className={`umk p${place}`} aria-hidden="true">
      {mark}
      <span className="umk-top" style={{ fontSize: Math.max(13, size * 0.32) }}>{["👑", "🥈", "🥉"][place - 1]}</span>
    </span>
  );
}

function nextChange(setAt: string | null): Date | null {
  if (!setAt) return null;
  const d = new Date(setAt);
  if (isNaN(+d)) return null;
  d.setDate(d.getDate() + CHANGE_DAYS);
  return d > new Date() ? d : null;
}

export function weekRange(start: string): string {
  const a = new Date(start + "T00:00:00");
  const b = new Date(a);
  b.setDate(a.getDate() + 6);
  return `${shortDate(a.toISOString())} – ${shortDate(b.toISOString())}`;
}

/** 🏛 The university board inside the Reyting tab: my university, today's ball, Kunlik 10,
 *  how to earn ball, the podium and the list. `data` comes from the tab (one request). */
export function OtmPanel({ data, onChanged, join, req, openPicker }: { data: Data; onChanged: () => void; join?: number; req?: boolean; openPicker?: boolean }) {
  // a friend's invite (otmjoin_<id>): open the picker on that university, unless it's already mine;
  // the bot's "Universitetni tanlash" (otmpick): open it when I have none
  const [picking, setPicking] = useState(() => (!!join && join !== data.mine?.id) || (!!openPicker && !data.mine));
  const [showZero, setShowZero] = useState(false);
  const lock = nextChange(data.mine?.set_at ?? null);
  const ranked = data.board.filter((b) => b.score > 0);     // universities with no ball this week are collapsed
  const zero = data.board.filter((b) => b.score <= 0);
  const top = ranked.slice(0, 3);
  const rest = ranked.slice(3);
  const max = Math.max(1, ...data.board.map((b) => b.score));
  const mineOnBoard = !!data.mine && data.board.some((b) => b.id === data.mine!.id);

  return (
    <>
      <OtmHero month={data.month} cert={data.cert} uni={data.mine ? data.mine.short || data.mine.name : ""} />
      {/* 🏆 the rating: it's what the tab is about */}
      {ranked.length === 0 ? (
        <div className="rt-empty"><span aria-hidden="true">🏛</span><p>{t("gOtmEmpty")}</p></div>
      ) : (
        <>
          <section className="otm-podium uni-podium" aria-label={t("gOtmTop3")}>
            {[top[1], top[0], top[2]].map((u, i) => u && <Step key={u.id} u={u} place={[2, 1, 3][i]} mine={u.id === data.mine?.id} />)}
          </section>
          {rest.length > 0 && (
            <div className="lb uni-lb">
              {rest.map((u, i) => <UniRow key={u.id} u={u} i={i} max={max} mine={u.id === data.mine?.id} />)}
            </div>
          )}
        </>
      )}
      {zero.length > 0 && (
        <>
          <button className="otm-zero-toggle" aria-expanded={showZero} onClick={() => { haptic.select(); setShowZero((v) => !v); }}>
            <span>{t("gOtmZero", { n: zero.length })}</span>
            <Icon name={showZero ? "up" : "down"} />
          </button>
          {showZero && (
            <div className="lb uni-lb">
              {zero.map((u, i) => <UniRow key={u.id} u={u} i={i} max={max} mine={u.id === data.mine?.id} zero />)}
            </div>
          )}
        </>
      )}
      {data.mine && !mineOnBoard && <p className="label" style={{ textAlign: "center" }}>{t("gOtmNotYet")}</p>}
      {/* ⚡ how to earn ball: right under the ranking */}
      <BallWays data={data} onPick={() => setPicking(true)} />

      <OtmInvite data={data} />

      {data.mine ? (
        <section className="otm-mine">
          <button className="otm-mine-main" onClick={() => go({ name: "otmUni", id: data.mine!.id })}>
            <UniMark u={data.mine} size={54} place={data.mine.score > 0 ? data.mine.rank : 0} />
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="label">{t("gOtmMine")}</span>
              <span className="nm ellipsis">{data.mine.short || data.mine.name}</span>
              <span className="dim ellipsis" style={{ fontSize: 13 }}>{data.mine.name}</span>
              <span className="otm-place">{data.mine.rank ? t("gOtmPlaceOf", { rank: data.mine.rank, n: data.total }) : t("gOtmNoBallYet")}</span>
            </span>
            <span className="otm-rank num" aria-label={data.mine.rank ? t("gOtmPlaceOf", { rank: data.mine.rank, n: data.total }) : t("gOtmNoBallYet")}>
              {data.mine.rank ? <>#{data.mine.rank}<small>/{data.total}</small></> : "—"}
            </span>
          </button>
          <div className="otm-mine-stats">
            <span><b className="num">{money(data.mine.score)}</b>{t("gBall")}</span>
            <span><b className="num">{data.mine.members}</b>{t("gOtmStudents")}</span>
            <button className="link" onClick={() => setPicking(true)} disabled={!!lock}>
              {lock ? t("gOtmChangeFrom", { date: shortDate(lock.toISOString()) }) : t("gOtmChange")}
            </button>
          </div>
        </section>
      ) : (
        <PickCta onClick={() => setPicking(true)} />
      )}

      <p className="note">{t("gOtmRules")}</p>

      {picking && (
        <UniPicker current={data.mine?.id ?? null} suggest={join} suggestReq={req}
          onClose={() => { setPicking(false); dropJoin(); }}
          onSaved={(id) => { setPicking(false); dropJoin(); patchGame({ university_id: id }); onChanged(); reloadGame(); }} />
      )}
    </>
  );
}

// ── ⚡ how to earn ball, right under the university ranking: every row opens the place that gives it (owner, 2026-12-21) ──
function BallWays({ data, onPick }: { data: Data; onPick: () => void }) {
  const avt = () => go({ name: "avtotest", lang: document.documentElement.lang === "ru" ? "ru" : "uz" });
  const rows: [string, TKey, TKey, () => void][] = [
    ["🗓️", "gWayDailyT", "gWayDailyB", () => go({ name: "daily" })],
    ["✅", "gWayAnyT", "gWayAnyB", () => go({ name: "library" })],
    ["🚗", "gWayAvtT", "gWayAvtB", avt],
    ["📝", "gWayExamT", "gWayExamB", avt],
    ["🩹", "gWayFixT", "gWayFixB", () => go({ name: "mistakes" })],
    ["➕", "gWayCreateT", "gWayCreateB", () => go({ name: "create" })],
    ["📣", "gWayInviteT", "gWayInviteB", () => (data.mine ? void shareUni(data.mine) : onPick())],
  ];
  return (
    <section className="otm-earn" aria-label={t("gOtmWays")}>
      <h3>{t("gOtmEarnTitle")}</h3>
      {rows.map(([e, title, ball, open]) => (
        <button key={title} className="otm-earn-row press" onClick={() => { haptic.select(); open(); }}>
          <span className="e" aria-hidden="true">{e}</span>
          <span className="nm">{t(title)}</span>
          <span className="b num">{t(ball)}</span>
          <Icon name="chevron" />
        </button>
      ))}
      <BallMeter today={data.ball_today} cap={data.ball_cap} />
    </section>
  );
}

// ── 🏆 "fight for your university": weekly board, monthly winners (owner, 2026-12-20) ──
function OtmHero({ month, cert, uni }: { month?: Data["month"]; cert?: Data["cert"]; uni: string }) {
  const left = month ? Math.max(0, Math.round((new Date(month.ends + "T23:59:59+05:00").getTime() - Date.now()) / 86_400_000)) : 0;
  return (
    <section className="otm-fight" aria-label={t("otmHeroTitle")}>
      <span className="cup" aria-hidden="true">🏆</span>
      <h2>{t("otmHeroTitle")}</h2>
      <p>{t("otmHeroText")}</p>
      {month && month.top.length > 0 && (
        <div className="otm-month">
          <span className="label">{t("otmMonthLeaders")}</span>
          <div className="row">
            {month.top.map((u) => (
              <span key={u.id} className={`chip r${u.rank}`}>
                <i aria-hidden="true">{["🥇", "🥈", "🥉"][u.rank - 1] ?? `${u.rank}.`}</i>
                <b>{u.short || u.name}</b>
                <span className="num">{money(u.score)}</span>
              </span>
            ))}
          </div>
          <span className="left">{left === 0 ? t("otmMonthLastDay") : t("otmMonthLeft", { n: left })}</span>
        </div>
      )}
      {cert && <CertLine cert={cert} uni={uni} />}
    </section>
  );
}

// ── 🎖 "Sertifikatgacha": how far this month's certificates are (owner, 2026-12-21) ──
function CertLine({ cert, uni }: { cert: NonNullable<Data["cert"]>; uni: string }) {
  const need = Math.max(0, cert.team_min - cert.ball);
  const team = cert.team_place
    ? need === 0
      ? t("certTeamOk", { uni, min: cert.team_min })
      : t("certTeamGap", { uni, place: cert.team_place, n: money(need) })
    : t("certTeamOut", { uni, min: cert.team_min });
  const pct = Math.min(100, Math.round((cert.ball / cert.team_min) * 100));
  return (
    <div className="otm-cert">
      <span className="seal" aria-hidden="true">🎖</span>
      <div className="body">
        <b className="title">{t("certTitle")}</b>
        <span className={cert.top_gap === 0 ? "line ok" : "line"}>
          {cert.top_gap === 0 ? t("certTopIn") : t("certTopGap", { n: money(cert.top_gap) })}
        </span>
        <span className={cert.team_place && need === 0 ? "line ok" : "line"}>{team}</span>
        {cert.team_place && need > 0 && (
          <span className="bar" role="progressbar" aria-valuemin={0} aria-valuemax={cert.team_min} aria-valuenow={cert.ball}>
            <i style={{ width: `${pct}%` }} />
          </span>
        )}
        <small>{t("certWhen")}</small>
      </div>
    </div>
  );
}

/** The invite link is one-shot: once the picker closes, a back or reload must not reopen it. */
function dropJoin() {
  if (/^#\/rating\/otm\/r?\d+/.test(location.hash)) history.replaceState(null, "", "#/rating/otm");
}

// ── 📣 invite friends for my university (owner's rule: ball only when a friend joins) ──

/** Opens Telegram's share sheet with my "join my university" link and an informative text. */
export async function shareUni(mine: NonNullable<Data["mine"]>): Promise<void> {
  haptic.select();
  try {
    const { start } = await api.otmInvite();
    const link = `https://t.me/${BOT_USERNAME}?start=${start}`;
    const uni = mine.short || mine.name;
    const text = mine.rank
      ? t("inviteShareRank", { uni, rank: mine.rank, score: money(mine.score), n: mine.members })
      : t("inviteShareNew", { uni });
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(text)}`);
  } catch (e) {
    toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
  }
}

/** The card: where my university stands, what one more friend is worth, and the share button.
 *  Without `data` it loads the OTM board itself (Kunlik 10 result). Nothing if no university. */
export function OtmInvite({ data }: { data?: Data }) {
  const [own, setOwn] = useState<Data | null>(null);
  useEffect(() => { if (!data) api.otm().then(setOwn).catch(() => {}); }, [data]);
  const d = data || own;
  const mine = d?.mine;
  if (!d || !mine) return null;
  const uni = mine.short || mine.name;
  const above = mine.rank && mine.rank > 1 ? d.board.find((b) => b.rank === mine.rank! - 1) : undefined;
  const line = !mine.rank ? t("inviteLineNew")
    : mine.rank === 1 ? t("inviteLineTop")
    : above ? t("inviteLineGap", { gap: money(Math.max(1, above.score - mine.score + 1)), rank: mine.rank - 1 })
    : t("inviteLineNew");
  return (
    <section className="otm-invite">
      <span className="mega" aria-hidden="true">📣</span>
      <div className="txt">
        <b>{t("inviteTitle", { uni })}</b>
        <span>{line}</span>
      </div>
      <ol className="inv-steps">
        <li><span>{t("inviteStep1")}</span><i>{t("inviteStep1Gain")}</i></li>
        <li><span>{t("inviteStep2")}</span><i>{t("inviteStep2Gain")}</i></li>
      </ol>
      <span className="note">
        {d.invites && d.invites.joined > 0
          ? t("inviteCounts", { n: d.invites.joined, m: d.invites.picked })
          : t("inviteNewOnly")}
      </span>
      {d.invites?.week_cap != null && (
        <span className="note num">{t("inviteWeek", { n: d.invites.week ?? 0, cap: d.invites.week_cap })}</span>
      )}
      <button className="btn btn-primary" onClick={() => shareUni(mine)}>{t("inviteBtn")}</button>
    </section>
  );
}

export function PickCta({ onClick }: { onClick: () => void }) {
  return (
    <button className="otm-pick-cta press" onClick={onClick}>
      <span className="e" aria-hidden="true">🎓</span>
      <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
        <b>{t("gOtmPick")}</b>
        <span>{t("gOtmPickSub")}</span>
      </span>
      <Icon name="chevron" />
    </button>
  );
}

// The steps come up 3 → 2 → 1, then the logos land and the scores count (ms), as on the players board.
const STEP_AT: Record<number, number> = { 3: 0, 2: 140, 1: 280 };

function Step({ u, place, mine }: { u: OtmRow; place: number; mine: boolean }) {
  const at = STEP_AT[place] ?? 0;
  return (
    <button className={`otm-step p${place} pl ${mine ? "me" : ""}`} onClick={() => go({ name: "otmUni", id: u.id })}>
      <span className="who-top" style={{ animationDelay: `${at + 320}ms` }}>
        {place === 1 && <span className="rays" aria-hidden="true" />}
        {place === 1 && <span className="sparks" aria-hidden="true"><i /><i /><i /><i /><i /></span>}
        {place === 1
          ? <span className="medal crown" aria-hidden="true">👑</span>
          : <span className="medal" aria-hidden="true">{["🥇", "🥈", "🥉"][place - 1]}</span>}
        <span className="uni-lift"><UniMark u={u} size={place === 1 ? 62 : 50} place={u.score > 0 ? place : 0} /></span>
      </span>
      <span className="nm ellipsis">{u.short || u.name}</span>
      <MoveChip move={u.move} isNew={u.new} delay={at + 700} />
      <span className="block" style={{ animationDelay: `${at}ms` }}>
        <b className="num"><CountUp value={u.score} delay={at + 260} /></b>
        <span>{t("gBall")} · {t("gOtmStudentsN", { n: u.members })}</span>
      </span>
    </button>
  );
}

function UniRow({ u, i, max, mine, zero }: { u: OtmRow; i: number; max: number; mine: boolean; zero?: boolean }) {
  const delay = 620 + Math.min(i, 12) * 45;
  return (
    <button className={`lb-row tap in uni-row ${mine ? "me" : ""}`} style={{ "--i": Math.min(i, 12) } as CSSProperties}
      onClick={() => go({ name: "otmUni", id: u.id })}>
      <span className="r num">{zero ? "—" : u.rank}{!zero && <MoveChip move={u.move} isNew={u.new} delay={delay + 380} />}</span>
      <UniMark u={u} size={36} place={!zero && u.score > 0 ? u.rank : 0} />
      <span className="who" style={{ display: "flex", flexDirection: "column", minWidth: 0, gap: 3 }}>
        <span className="ellipsis">{u.short || u.name}</span>
        <span className="uni-bar" aria-hidden="true">
          <i style={{ transform: `scaleX(${Math.max(0.04, u.score / max)})`, animationDelay: `${delay + 120}ms` }} />
        </span>
        <span className="label ellipsis" style={{ fontWeight: 700 }}>{u.region} · {t("gOtmStudentsN", { n: u.members })}</span>
      </span>
      <span className="sc num" style={{ color: "var(--accent)" }}><CountUp value={u.score} delay={delay} ms={700} /></span>
    </button>
  );
}

// ── picker: search, grouped by kind ──

export function UniPicker({ current, onClose, onSaved, suggest, suggestReq, intro }: {
  current: number | null; onClose: () => void; onSaved: (id: number) => void;
  suggest?: number;                     // a friend's university (their invite): shown first
  suggestReq?: boolean;                 // suggest is the one I asked for (an admin added it)
  intro?: boolean;                      // the app asked by itself (UniPrompt): say why, offer "later"
}) {
  const [items, setItems] = useState<University[] | null>(null);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);       // "my university isn't in the list" form
  const g = useGame();
  // 🎉 the first pick, nothing earned today: one step into Kunlik 10 (45% of those who picked a
  // university on day one and answered nothing never came back; owner, 2026-12-29)
  const [firstBall, setFirstBall] = useState<{ id: number; name: string } | null>(null);

  useEffect(() => {
    api.universities(suggest).then((r) => setItems(r.items)).catch(() => { toast(t("loadError"), "bad"); onClose(); });
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const needle = q.trim().toLocaleLowerCase();
  const groups = useMemo(() => {
    const hit = (items || []).filter((u) => !needle ||
      `${u.name} ${u.short} ${u.region}`.toLocaleLowerCase().includes(needle));
    const friend = !needle && suggest ? hit.filter((u) => u.id === suggest) : [];
    return [["friend", friend] as const, ...KINDS.map((k) => [k, hit.filter((u) => (KINDS as readonly string[]).includes(u.kind) ? u.kind === k : k === "Boshqa")] as const)]
      .filter(([, list]) => list.length);
  }, [items, needle]);

  const choose = async (u: University) => {
    if (u.id === current) return onClose();
    if (!(await confirmDialog(t("gOtmConfirm", { name: u.short || u.name, n: CHANGE_DAYS })))) return;
    setBusy(true);
    try {
      const r = await api.setUniversity(u.id);
      haptic.ok();
      toast(r.invite_bonus ? t("inviteBonus", { name: u.short || u.name, n: r.invite_bonus })
        : t("gOtmSaved", { name: u.short || u.name }), "ok");
      if (current === null && g?.phase2 && !(g.ball_today || 0)) {
        setFirstBall({ id: u.id, name: u.short || u.name });
        api.seen("first_ball").catch(() => {});
      } else onSaved(u.id);
    } catch (e) {
      const s = (e as ApiError).status;
      toast(s === 409 ? t("gOtmTooSoon") : s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  if (firstBall) {
    const done = () => onSaved(firstBall.id);
    return (
      <div className="sheet-wrap" role="dialog" aria-modal="true" aria-label={t("firstBallT", { name: firstBall.name })} onClick={done}>
        <div className="sheet otm-first" onClick={(e) => e.stopPropagation()}>
          <span className="grab" aria-hidden="true" />
          <p className="otm-first-icon" aria-hidden="true">🎉</p>
          <h2>{t("firstBallT", { name: firstBall.name })}</h2>
          <p className="muted">{t("firstBallB")}</p>
          <button className="btn btn-primary btn-lg btn-block" onClick={() => { haptic.select(); api.seen("first_ball_go").catch(() => {}); done(); go({ name: "daily" }); }}>
            ⚔️ {t("firstBallGo")}
          </button>
          <button className="btn btn-secondary btn-block" onClick={done}>{t("later")}</button>
        </div>
      </div>
    );
  }

  return (
    <div className="sheet-wrap" role="dialog" aria-modal="true" aria-label={t("gOtmPick")} onClick={onClose}>
      <div className="sheet otm-picker" onClick={(e) => e.stopPropagation()}>
        <span className="grab" aria-hidden="true" />
        {asking && items ? (
          <UniRequestForm items={items} initial={q} onBack={() => setAsking(false)}
            onExists={(id) => { const u = items.find((x) => x.id === id); setAsking(false); setQ(u ? u.short || u.name : ""); }}
            onSent={onClose} />
        ) : (
          <>
          <h2>{t("gOtmPick")}</h2>
          {intro && <p className="otm-picker-why">{t("uniPromptWhy")}</p>}
          <label className="lib-search">
            <span className="muted"><Icon name="search" size={18} /></span>
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("gOtmSearch")} aria-label={t("gOtmSearch")} autoFocus={!intro} />
            {q && <button type="button" className="clear" aria-label={t("close")} onClick={() => setQ("")}><Icon name="x" size={14} /></button>}
          </label>
          <div className="otm-picker-list">
            {!items && <div className="empty"><Spinner /></div>}
            {items && groups.length === 0 && <p className="empty">{t("emptySearch")}</p>}
            {groups.map(([kind, list]) => (
              <section key={kind}>
                <h3 className="label">{kind === "friend" ? t(suggestReq ? "uniReqAdded" : "gOtmFriendUni") : `${t(("uniKind_" + kind) as TKey)} · ${list.length}`}</h3>
                {list.map((u) => (
                  <button key={u.id} className={`otm-opt ${u.id === current ? "on" : ""}`} disabled={busy} onClick={() => choose(u)}>
                    <UniMark u={u} size={38} />
                    <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                      <b className="ellipsis">{u.short}</b>
                      <span className="dim" style={{ fontSize: 13, lineHeight: 1.3 }}>{u.name}</span>
                    </span>
                    <span className="label" style={{ flexShrink: 0 }}>{u.region}</span>
                  </button>
                ))}
              </section>
            ))}
            {items && (
              <button className={`otm-missing ${groups.length === 0 ? "big" : ""}`} onClick={() => setAsking(true)}>
                <span aria-hidden="true">➕</span>
                <span><b>{t("uniReqOpen")}</b><span>{t("uniReqOpenSub")}</span></span>
              </button>
            )}
          </div>
          <p className="note">{t("gOtmPickNote", { n: CHANGE_DAYS })}</p>
          {intro && <button className="btn btn-secondary" onClick={onClose}>{t("later")}</button>}
          </>
        )}
      </div>
    </div>
  );
}

// ── 🏛 "choose your university": asked by the app itself (owner, 2026-12-20) ──
// Users with no university get the picker about a second after opening, never on top of
// another sheet (the daily gift opens first; the picker waits until it is closed). Skipped: asked again after 3 days, 3 times at most (per device).
const PROMPT_KEY = "uni_prompt";
const PROMPT_EVERY_MS = 3 * 86_400_000;
const PROMPT_MAX = 3;

export function promptDue(now = Date.now()): boolean {
  try {
    const s = JSON.parse(localStorage.getItem(PROMPT_KEY) || "{}") as { n?: number; at?: number };
    return (s.n || 0) < PROMPT_MAX && now - (s.at || 0) >= PROMPT_EVERY_MS;
  } catch {
    return false;                         // storage blocked: don't nag on every open
  }
}

function promptShown() {
  try {
    const s = JSON.parse(localStorage.getItem(PROMPT_KEY) || "{}") as { n?: number };
    localStorage.setItem(PROMPT_KEY, JSON.stringify({ n: (s.n || 0) + 1, at: Date.now() }));
  } catch { /* storage blocked */ }
}

export function UniPrompt({ off }: { off?: boolean }) {
  const g = useGame();
  const [open, setOpen] = useState(false);
  const ready = !off && !!g && !!g.phase2 && !g.university_id;     // other sheets (the 🎁 gift) go first: see below
  useEffect(() => {
    if (!ready || open || !promptDue()) return;
    // wait until no other sheet (the gift, a dialog) is open, then ask once
    const id = window.setInterval(() => {
      if (document.querySelector(".sheet-wrap")) return;
      window.clearInterval(id);
      promptShown();
      api.seen("uni_prompt").catch(() => {});
      setOpen(true);
    }, 900);
    return () => window.clearInterval(id);
  }, [ready]);
  if (!open) return null;
  return (
    <UniPicker current={null} intro onClose={() => setOpen(false)}
      onSaved={(id) => { setOpen(false); patchGame({ university_id: id }); reloadGame(); }} />
  );
}

// ── ➕ "my university isn't in the list": the request goes to the admins through the bot ──
function UniRequestForm({ items, initial, onBack, onExists, onSent }: {
  items: University[]; initial: string; onBack: () => void; onExists: (id: number) => void; onSent: () => void;
}) {
  const [f, setF] = useState<UniRequest>({ name: initial.trim(), short: "", region: "", kind: "Davlat" });
  const [busy, setBusy] = useState(false);
  const regions = useMemo(() => [...new Set(items.map((u) => u.region).filter(Boolean))].sort(), [items]);
  const name = f.name.trim(), region = f.region.trim(), short = (f.short || "").trim();
  const valid = name.length >= 3 && name.length <= 150 && region.length >= 2 && region.length <= 60 && short.length <= 16
    && (short.length === 0 || short.length >= 2);

  const send = async () => {
    if (!valid || busy) return;
    setBusy(true);
    try {
      const r = await api.uniRequest({ name, short: short || null, region, kind: f.kind });
      if (r.ok) {
        haptic.ok();
        toast(t("uniReqSent"), "ok");
        onSent();
      } else if (r.reason === "exists" && r.university_id) {
        toast(t("uniReqExists"), "info");
        onExists(r.university_id);
      } else {
        toast(t(r.reason === "duplicate" ? "uniReqDuplicate" : r.reason === "limit" ? "uniReqLimit" : "loadError"), "bad");
      }
    } catch (e) {
      toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="uni-req" role="group" aria-label={t("uniReqTitle")}>
      <button className="link back" onClick={onBack}><Icon name="back" size={16} />{t("uniReqBack")}</button>
      <h3>{t("uniReqTitle")}</h3>
      <p className="dim">{t("uniReqSub")}</p>
      <label className="field">
        <span>{t("uniReqName")}</span>
        <input value={f.name} maxLength={150} onChange={(e) => setF({ ...f, name: e.target.value })}
          placeholder={t("uniReqNamePh")} autoComplete="off" />
      </label>
      <label className="field">
        <span>{t("uniReqShort")}</span>
        <input value={f.short || ""} maxLength={16} onChange={(e) => setF({ ...f, short: e.target.value })}
          placeholder="TDAU" autoComplete="off" />
      </label>
      <label className="field">
        <span>{t("uniReqRegion")}</span>
        <input value={f.region} maxLength={60} list="uni-regions" onChange={(e) => setF({ ...f, region: e.target.value })}
          placeholder={t("uniReqRegionPh")} autoComplete="off" />
        <datalist id="uni-regions">{regions.map((r) => <option key={r} value={r} />)}</datalist>
      </label>
      <div className="field">
        <span>{t("uniReqKind")}</span>
        <div className="uni-req-kinds" role="radiogroup">
          {KINDS.map((k) => (
            <button key={k} role="radio" aria-checked={f.kind === k} className={f.kind === k ? "on" : ""}
              onClick={() => setF({ ...f, kind: k })}>{t(("uniReqKind_" + k) as TKey)}</button>
          ))}
        </div>
      </div>
      <button className="btn btn-primary" disabled={!valid || busy} onClick={send}>
        {busy ? <Spinner /> : t("uniReqSend")}
      </button>
    </div>
  );
}

// ── one university: place and top students ──

export function OtmUni({ id }: { id: number }) {
  const [data, setData] = useState<OtmPage | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => {
    setErr(null);
    api.otmPage(id).then(setData).catch((e: ApiError) =>
      setErr(e.status === 404 ? t("gOtmOff") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, [id]);

  return (
    <div className="page otm stagger">
      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!data && !err && <div className="empty"><Spinner /></div>}
      {data && (
        <>
          <header className="otm-uni-head">
            <UniMark u={data} size={72} place={data.score > 0 ? data.rank : 0} />
            <h1>{data.short || data.name}</h1>
            <p className="dim">{data.name}</p>
            <span className="label">{data.region} · {t(("uniKind_" + ((KINDS as readonly string[]).includes(data.kind) ? data.kind : "Boshqa")) as TKey)}</span>
            <div className="otm-mine-stats" style={{ justifyContent: "center" }}>
              <span><b className="num">{data.rank ? `#${data.rank}` : "—"}</b>{t("gOtmPlace")}</span>
              <span><b className="num">{money(data.score)}</b>{t("gBall")}</span>
              <span><b className="num">{data.members}</b>{t("gOtmStudents")}</span>
            </div>
          </header>

          <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div className="section-title"><h2>🎓 {t("gOtmTopStudents")}</h2></div>
            <StudentList id={data.id} students={data.students} onStale={load} />
          </section>
        </>
      )}
    </div>
  );
}

/** A university's students this week: framed avatars, ball, cards that open. */
export function StudentList({ id, students, onStale }: { id: number; students: OtmStudent[]; onStale: () => void }) {
  const [card, setCard] = useState<{ pos: number; name: string } | null>(null);
  const [photos, setPhotos] = useState<Record<string, string>>({});
  useEffect(() => {                                   // 🖼 photos come after the list, never block it
    if (students.length) api.otmAvatars(id).then((r) => setPhotos(r.items || {})).catch(() => {});
  }, [id, students]);
  if (!students.length) return <div className="rt-empty"><span aria-hidden="true">🎓</span><p>{t("gOtmNoStudents")}</p></div>;
  return (
    <>
      <div className="lb">
        {students.map((s, i) => {
          const inner = (
            <>
              <span className={`r num ${s.rank <= 3 ? "medal" : ""}`}>{s.rank <= 3 ? ["🥇", "🥈", "🥉"][s.rank - 1] : s.rank}</span>
              <GameAvatar letter={initial(s.first_name)} level={s.level} frame={s.frame} size={34} ring={false} photo={photos[s.pos]}
                place={s.place} uniPlace={s.uni_place} still={boardStill(s.frame, s.rank, !!(s.place || s.uni_place))} />
              <span className="who ellipsis">{shownName(s.first_name)}<NameEmoji id={s.emoji} />{s.is_me ? ` (${t("lbYou")})` : ""}</span>
              <span className="sc num" style={{ color: "var(--accent)" }}>{t("ballN", { n: s.ball })}</span>
              {s.can_open && <span className="muted" aria-hidden="true"><Icon name="chevron" /></span>}
            </>
          );
          return s.can_open ? (
            <button key={s.pos} className={`lb-row tap in ${s.is_me ? "me" : ""}`} style={{ "--i": Math.min(i, 12) } as CSSProperties} onClick={() => setCard({ pos: s.pos, name: s.first_name })}>{inner}</button>
          ) : (
            <div key={s.pos} className={`lb-row in ${s.is_me ? "me" : ""}`} style={{ "--i": Math.min(i, 12) } as CSSProperties}>{inner}</div>
          );
        })}
      </div>
      {card && (
        <PlayerSheet pos={card.pos} name={card.name} ball onClose={() => setCard(null)} onStale={onStale}
          load={() => api.otmPlayer(id, card.pos, card.name)} />
      )}
    </>
  );
}
