// 🎮 Gamification phase 1 on the client: one shared state (level, ⭐, 🎁, 🏅, shop),
// the daily gift sheet, the framed avatar with its level ring, badges and the shop.
// The server decides everything (prices, rewards, grants); this file only shows it.
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type GameBadge, type GameState, type PlayerCard, type ShopItem } from "./api";
import { t, money, type TKey } from "./i18n";
import { haptic } from "./tg";
import { Spinner, toast } from "./ui";

// ── shared state: one request per screen load, every screen sees the same copy ──

let cache: GameState | null | undefined;          // undefined: not loaded, null: game is off
let inflight: Promise<GameState | null> | null = null;
const listeners = new Set<(g: GameState | null) => void>();
const announced = new Set<string>();

function publish(g: GameState | null) {
  cache = g;
  listeners.forEach((f) => f(g));
}

export function reloadGame(): Promise<GameState | null> {
  if (inflight) return inflight;
  inflight = api.game()
    .then((g) => { announce(g); publish(g); return g; })
    .catch((e: ApiError) => {
      // 404: switched off on the server; anything else: keep what we had, hide nothing new
      if (e.status === 404 || cache === undefined) publish(null);
      return cache ?? null;
    })
    .finally(() => { inflight = null; });
  return inflight;
}

export function patchGame(patch: Partial<GameState>) {
  if (cache) publish({ ...cache, ...patch });
}

/** The game state, loaded again on every mount (that is when new badges are granted). */
export function useGame(): GameState | null | undefined {
  const [g, setG] = useState<GameState | null | undefined>(cache);
  useEffect(() => {
    listeners.add(setG);
    reloadGame();
    return () => { listeners.delete(setG); };
  }, []);
  return g;
}

/** New badges and a level up are shown once per app session. */
function announce(g: GameState) {
  const parts: string[] = [];
  if (g.level_up && !announced.has("lvl" + g.level)) {
    announced.add("lvl" + g.level);
    parts.push(t("gLevelUp", { n: g.level }));
  }
  for (const key of g.new_badges) {
    if (announced.has(key)) continue;
    announced.add(key);
    const b = g.badges.find((x) => x.key === key);
    parts.push(`${BADGE_ICON[key] || "🏅"} ${badgeName(key)}${b ? ` +${b.stars} ⭐` : ""}`);
  }
  if (g.frozen_today.length && !announced.has("ice" + g.frozen_today[0])) {
    announced.add("ice" + g.frozen_today[0]);
    parts.push(t("gFrozeN", { n: g.frozen_today.length }));
  }
  if (parts.length) {
    haptic.ok();
    toast(parts.join(" · "), "ok");
  }
}

// ── badges ──

export const BADGE_ICON: Record<string, string> = {
  first_quiz: "🎯", quizzes_10: "📚", quizzes_50: "🏛️", perfect: "💯", perfect_10: "👑",
  answers_100: "✍️", answers_1000: "🧠", streak_7: "🔥", streak_30: "☄️", streak_100: "🌋",
  creator: "✏️", creator_10: "🖋️", avt_exam: "🚗", early: "🌅", night: "🦉",
  gift_week: "🎁", freeze_used: "🧊", level_5: "⭐", level_10: "🌟", fixed_50: "🩹",
  duel_win: "⚔️", duel_win_10: "🥇", duel_win_50: "🏆", invite_3: "🤝", invite_10: "📣", invite_30: "🎺",
  ball_500: "🎓", ball_2000: "🏰", ball_10000: "🌠", kunlik_7: "🗓️", kunlik_30: "📆", kunlik_perfect: "💎",
  conqueror: "🗺️", win_streak_3: "🔥", flawless_duel: "✨", champion_week: "🥇", certificate: "📜",
  kunlik_early: "⚡", author_50: "👥", comeback: "🔄",
};

export function badgeName(key: string): string {
  return t(("b_" + key) as TKey);
}

const GROUPS: GameBadge["group"][] = ["learn", "kunlik", "duel", "otm", "streak", "create", "level"];

export function BadgeGrid({ badges }: { badges: GameBadge[] }) {
  return (
    <div className="bdg-groups">
      {GROUPS.map((grp) => {
        const list = badges.filter((b) => b.group === grp);
        if (!list.length) return null;
        return (
          <div key={grp} className="bdg-group">
            <span className="label">{t(("bg_" + grp) as TKey)}</span>
            <div className="bdg-grid">
              {list.map((b) => (
                <div key={b.key} className={`bdg ${b.earned ? "on" : ""}`} title={b.secret && !b.earned ? t("bSecret") : badgeName(b.key)}>
                  <span className="ic" aria-hidden="true">{b.secret && !b.earned ? "❔" : BADGE_ICON[b.key] || "🏅"}</span>
                  <span className="nm">{b.secret && !b.earned ? t("bSecret") : badgeName(b.key)}</span>
                  <span className="st num">{b.earned ? "✓" : `+${b.stars} ⭐`}</span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── avatar with frame and level ring ──

const SHOWN = /[\p{L}\p{N}\p{Extended_Pictographic}]/u;

/** The first letter for an avatar: a whole character (emoji, 𝒦…), plain when Unicode has one.
 *  Names that are only dots or symbols ("." "...") get 👤 instead of a dot. */
export function initial(name?: string | null): string {
  const chars = Array.from((name || "").normalize("NFKC").trim());
  const ch = chars.find((c) => SHOWN.test(c));
  return ch ? ch.toUpperCase() : "👤";
}

/** A name to show: "O'yinchi" when it has no letter, digit or emoji (e.g. "."). */
export function shownName(name?: string | null): string {
  const n = (name || "").trim();
  return SHOWN.test(n) ? n : t("lbPlayer");
}

// ── 🏅 tiers: how a level looks everywhere (ring, badge, name on the card) ──

export type Tier = "stone" | "bronze" | "silver" | "gold" | "diamond" | "legend";
const TIERS: [number, Tier][] = [[30, "legend"], [20, "diamond"], [10, "gold"], [5, "silver"], [3, "bronze"], [1, "stone"]];

export function tierOf(level?: number | null): Tier {
  const lv = level || 1;
  return (TIERS.find(([min]) => lv >= min) || TIERS[TIERS.length - 1])[1];
}

export function tierName(level?: number | null): string {
  const k = tierOf(level);
  return t(("tier" + k[0].toUpperCase() + k.slice(1)) as TKey);
}

// ── numbers that count up (scores on the boards) ──

const reduceMotion = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Counts from the last shown value (0 on first show) to `value`; plain number with reduced motion. */
export function CountUp({ value, delay = 0, ms = 900 }: { value: number; delay?: number; ms?: number }) {
  const [shown, setShown] = useState(() => (reduceMotion() ? value : 0));
  const last = useRef(shown);
  useEffect(() => {
    if (reduceMotion()) { last.current = value; setShown(value); return; }
    let raf = 0;
    const from = last.current;
    const start = performance.now() + delay;
    const tick = (now: number) => {
      const p = Math.min(1, Math.max(0, (now - start) / ms));
      const e = 1 - Math.pow(1 - p, 3);                  // ease-out cubic
      last.current = Math.round(from + (value - from) * e);
      setShown(last.current);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value, delay, ms]);
  return <>{money(shown)}</>;
}

/** ▲2 / ▼1 / NEW since yesterday on this week's board; nothing when unchanged or unknown. */
export function MoveChip({ move, isNew, delay = 0 }: { move?: number; isNew?: boolean; delay?: number }) {
  const style = { animationDelay: `${delay}ms` };
  if (isNew) return <span className="mv new" style={style} title={t("lbNewHint")}>{t("lbNew")}</span>;
  if (!move) return null;
  const up = move > 0;
  return (
    <span className={`mv ${up ? "up" : "down"} num`} style={style} aria-label={t(up ? "lbUp" : "lbDown", { n: Math.abs(move) })}>
      <span aria-hidden="true">{up ? "▲" : "▼"}</span>{Math.abs(move)}
    </span>
  );
}

export function GameAvatar({ letter, level, into, need, frame, size = 56, ring = true, photo }: {
  letter: string; level?: number; into?: number; need?: number; frame?: number; size?: number; ring?: boolean;
  photo?: string;                       // 🖼 a data URL or Telegram URL; the letter shows until it loads
}) {
  const pct = need ? Math.min(1, Math.max(0, (into || 0) / need)) : 0;
  const showRing = ring && level != null;
  return (
    <span className={`gav ${frame ? "fr-" + frame : ""} ${showRing ? "" : "bare"} ${level != null ? "t-" + tierOf(level) : ""}`}
      style={{ width: size + 22, height: size + 22 }}
      aria-label={level ? `${t("gLevelN", { n: level })} · ${tierName(level)}` : undefined}>
      {showRing && (
        <svg className="ring" viewBox="0 0 36 36" aria-hidden="true">
          <circle cx="18" cy="18" r="17" className="bg" />
          {pct > 0 && <circle cx="18" cy="18" r="17" className="fg" pathLength={100} strokeDasharray={`${pct * 100},100`} />}
        </svg>
      )}
      <span className="face" style={{ width: size, height: size, fontSize: size * 0.43 }} aria-hidden="true">
        {letter}
        {photo && <img src={photo} alt="" loading="lazy" decoding="async" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
      </span>
      {level != null && <span className="lv num">{level}</span>}
    </span>
  );
}

// ── the strip under the home header: level, XP, ⭐, 🔥 ──

export function GameBar({ g, onOpen, onGift }: { g: GameState; onOpen: () => void; onGift: () => void }) {
  const pct = g.need ? Math.round((g.into / g.need) * 100) : 0;
  return (
    <div className="gbar">
      <button className="main" onClick={onOpen} aria-label={`${t("gLevelN", { n: g.level })}, ${g.stars} ⭐`}>
        <span className={`lvl num t-${tierOf(g.level)}`} title={tierName(g.level)}>{t("gLv")} {g.level}</span>
        <span className="xp">
          <span className="track"><span className="fill" style={{ width: pct + "%" }} /></span>
          <span className="cap num">{t("gXpOf", { a: g.into, b: g.need })}</span>
        </span>
        <span className="pill star num">⭐ {money(g.stars)}</span>
        <span className={`pill fire num ${g.streak.today ? "" : "cold"}`}>🔥 {g.streak.current}</span>
      </button>
      {!g.gift.claimed_today && (
        <button className="gift-btn" onClick={onGift} aria-label={t("gGiftOpen")}><span aria-hidden="true">🎁</span></button>
      )}
    </div>
  );
}

// ── 🎁 daily gift ──

export function GiftSheet({ g, onClose }: { g: GameState; onClose: () => void }) {
  const [busy, setBusy] = useState(false);
  const step = g.gift.step;          // the day that opens now (1..7)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const claim = async () => {
    setBusy(true);
    try {
      const r = await api.gift();
      if (r.claimed) {
        // one screen only (owner, 2026-12-20): close at once, say what was added in a toast
        haptic.ok();
        patchGame({ stars: r.stars, freezes: r.freezes, gift: { ...g.gift, claimed_today: true, step: r.step } });
        toast(t("gGiftGot", { n: r.stars_added }) + (r.freeze_added ? " · 🧊" : "") + ". " + t("gGiftBack"), "ok");
        onClose();
      } else {
        patchGame({ gift: { ...g.gift, claimed_today: true } });
        onClose();
      }
    } catch (e) {
      toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sheet-wrap" role="dialog" aria-modal="true" aria-labelledby="gift-title" onClick={onClose}>
      <div className="sheet gift" onClick={(e) => e.stopPropagation()}>
        <span className="grab" aria-hidden="true" />
        <div className="gift-box" aria-hidden="true">🎁</div>
        <h2 id="gift-title">{t("gGiftTitle")}</h2>
        <p className="dim" style={{ textAlign: "center" }}>{t("gGiftSub")}</p>
        <ol className="gift-days">
          {g.gift.rewards.map((n, i) => {
            const day = i + 1;
            const state = day < step ? "done" : day === step ? "now" : "next";
            return (
              <li key={day} data-state={state} className={day === 7 ? "big" : ""}>
                <span className="d">{t("gDayN", { n: day })}</span>
                <span className="r" aria-hidden="true">{state === "done" ? "✓" : day === 7 ? "🎁" : "⭐"}</span>
                <span className="n num">{n}{day === 7 ? " + 🧊" : ""}</span>
              </li>
            );
          })}
        </ol>
        <button className="btn btn-primary press" onClick={claim} disabled={busy}>
          {busy ? <Spinner /> : t("gClaim", { n: g.gift.rewards[step - 1] ?? 0 })}
        </button>
      </div>
    </div>
  );
}

/** Open the gift sheet by itself once per Tashkent day (per device), if it is not taken yet. */
export function useAutoGift(g: GameState | null | undefined): [boolean, () => void, () => void] {
  const [open, setOpen] = useState(false);
  const key = "gift_seen_" + (g?.streak.week[g.streak.week.length - 1]?.day || "");
  useEffect(() => {
    if (!g || g.gift.claimed_today) return;
    try {
      if (sessionStorage.getItem(key) || localStorage.getItem(key)) return;
      localStorage.setItem(key, "1");
    } catch { /* storage blocked: still show it */ }
    setOpen(true);
  }, [g?.gift.claimed_today, key]);
  return [open, () => setOpen(true), () => setOpen(false)];
}

// ── 🛍 shop ──

export function Shop({ g, letter }: { g: GameState; letter: string }) {
  const [busy, setBusy] = useState<string | null>(null);

  const buy = async (item: ShopItem) => {
    setBusy(item.id);
    try {
      await api.buy(item.id);
      haptic.ok();
      toast(t("gBought"), "ok");
      await reloadGame();
    } catch (e) {
      const s = (e as ApiError).status;
      toast(s === 409 ? t("gNoStars") : s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(null);
    }
  };
  const wear = async (frame: number) => {
    setBusy("wear" + frame);
    try {
      await api.wearFrame(frame);
      haptic.tap();
      patchGame({ frame, shop: g.shop.map((x) => ({ ...x, worn: x.frame === frame && frame > 0 })) });
    } catch {
      toast(t("loadError"), "bad");
    } finally {
      setBusy(null);
    }
  };

  const freeze = g.shop.find((x) => x.id === "freeze");
  const frames = g.shop.filter((x) => x.frame);
  return (
    <div className="shop">
      {freeze && (
        <div className="shop-row">
          <span className="ic" aria-hidden="true">🧊</span>
          <span className="tx">
            <span className="nm">{t("gFreeze")}</span>
            <span className="label">{t("gFreezeSub", { n: freeze.held ?? 0, m: freeze.max ?? 2 })}</span>
          </span>
          <button className="btn btn-secondary buy num" disabled={!freeze.can_buy || busy !== null} onClick={() => buy(freeze)}>
            {busy === "freeze" ? <Spinner /> : `${freeze.price} ⭐`}
          </button>
        </div>
      )}
      <div className="frames">
        {frames.map((f) => (
          <div key={f.id} className={`frame-card ${f.worn ? "worn" : ""}`}>
            <GameAvatar letter={letter} frame={f.frame} size={44} />
            <span className="nm">{t(("frame_" + f.frame) as TKey)}</span>
            {f.owned ? (
              <button className="btn btn-secondary sm" disabled={busy !== null}
                onClick={() => wear(f.worn ? 0 : f.frame!)}>{f.worn ? t("gTakeOff") : t("gWear")}</button>
            ) : (
              <button className="btn btn-secondary sm num" disabled={!f.can_buy || busy !== null} onClick={() => buy(f)}>
                {busy === f.id ? <Spinner /> : `${f.price} ⭐`}
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// ── 👤 a player's card, opened from this week's rating ──

export function PlayerSheet({ pos, name, onClose, onStale, load, ball }: {
  pos: number; name: string; onClose: () => void; onStale: () => void;
  load?: () => Promise<PlayerCard>;     // a university's page passes its own loader
  ball?: boolean;                       // the score is ball, not correct answers
}) {
  const [c, setC] = useState<PlayerCard | null>(null);

  useEffect(() => {
    (load ? load() : api.player(pos, name)).then(setC).catch((e: ApiError) => {
      if (e.status === 409) { toast(t("gBoardMoved")); onStale(); }
      else if (e.status === 403) toast(t("gHiddenCard"));
      else toast(e.status === 0 ? t("offline") : t("loadError"), "bad");
      onClose();
    });
  }, [pos, name]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="sheet-wrap" role="dialog" aria-modal="true" aria-label={name} onClick={onClose}>
      <div className="sheet pcard" onClick={(e) => e.stopPropagation()}>
        <span className="grab" aria-hidden="true" />
        {!c && <div className="empty"><Spinner /></div>}
        {c && (
          <>
            <div className="pc-head">
              <GameAvatar letter={initial(c.first_name)} level={c.level} into={c.into} need={c.need} frame={c.frame} size={84} />
              <h2 className="ellipsis">{shownName(c.first_name)}{c.is_me ? ` (${t("lbYou")})` : ""}</h2>
              <span className={`pc-tier t-${tierOf(c.level)}`}>{t("gLevelN", { n: c.level })} · {tierName(c.level)}</span>
              <span className="dim num">#{c.rank} · {ball ? t("ballN", { n: c.correct }) : t("correctN", { n: c.correct })}</span>
              {c.frame > 0 && <span className="pc-frame">{t(("frame_" + c.frame) as TKey)}</span>}
            </div>
            <div className="pc-stats">
              <div><span className="v num">{c.level}</span><span className="k">{t("gLevel")}</span></div>
              <div><span className="v num">🔥 {c.streak.current}</span><span className="k">{t("streak")}</span></div>
              <div><span className="v num">{c.streak.best}</span><span className="k">{t("gBest")}</span></div>
              <div><span className="v num">{c.badges.length}/{c.badges_total}</span><span className="k">{t("gBadges")}</span></div>
            </div>
            {c.badges.length > 0 ? (
              <div className="pc-badges">
                {c.badges.map((k) => (
                  <span key={k} className="pc-badge" title={badgeName(k)}>
                    <span className="ic" aria-hidden="true">{BADGE_ICON[k] || "🏅"}</span>
                    <span className="nm">{badgeName(k)}</span>
                  </span>
                ))}
              </div>
            ) : (
              <p className="dim" style={{ textAlign: "center" }}>{t("gNoBadgesYet")}</p>
            )}
            <button className="btn btn-secondary press" onClick={onClose}>{t("close")}</button>
          </>
        )}
      </div>
    </div>
  );
}

/** "Hide my profile" switch: the name stays in the rating, the card does not open. */
export function PrivacyRow({ g }: { g: GameState }) {
  const [busy, setBusy] = useState(false);
  const flip = async () => {
    setBusy(true);
    try {
      const r = await api.privacy(!g.hidden);
      haptic.tap();
      patchGame({ hidden: r.hidden });
    } catch {
      toast(t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button className="row-link" role="switch" aria-checked={g.hidden} onClick={flip} disabled={busy}>
      <span className="badge slate" aria-hidden="true">{g.hidden ? "🙈" : "👀"}</span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
        <span style={{ fontWeight: 900 }}>{t("gHideProfile")}</span>
        <span className="label">{t("gHideProfileSub")}</span>
      </span>
      <span className={`switch ${g.hidden ? "on" : ""}`} aria-hidden="true"><span /></span>
    </button>
  );
}

/** 🔔 Evening reminders (20:00 in the bot): on by default, one switch to turn them off. */
export function RemindRow({ g }: { g: GameState }) {
  const [busy, setBusy] = useState(false);
  const on = !g.remind_off;
  const flip = async () => {
    setBusy(true);
    try {
      const r = await api.remind(on);
      haptic.tap();
      patchGame({ remind_off: r.remind_off });
    } catch {
      toast(t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button className="row-link" role="switch" aria-checked={on} onClick={flip} disabled={busy}>
      <span className="badge slate" aria-hidden="true">{on ? "🔔" : "🔕"}</span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
        <span style={{ fontWeight: 900 }}>{t("gRemind")}</span>
        <span className="label">{t("gRemindSub")}</span>
      </span>
      <span className={`switch ${on ? "on" : ""}`} aria-hidden="true"><span /></span>
    </button>
  );
}

/** Today's ball toward the university, out of the daily cap. */
export function BallMeter({ today, cap }: { today: number; cap: number }) {
  const pct = cap ? Math.min(100, (today / cap) * 100) : 0;
  return (
    <div className="ball-meter" role="progressbar" aria-valuemin={0} aria-valuemax={cap} aria-valuenow={today}
      aria-label={t("gBallToday")}>
      <span className="k">🏛 {t("gBallToday")}</span>
      <span className="track"><span className="fill" style={{ width: pct + "%" }} /></span>
      <span className="v num">{today}<i>/{cap}</i></span>
    </div>
  );
}
