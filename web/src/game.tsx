// 🎮 Gamification phase 1 on the client: one shared state (level, ⭐, 🎁, 🏅, shop),
// the daily gift sheet, the framed avatar with its level ring, badges and the shop.
// The server decides everything (prices, rewards, grants); this file only shows it.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, ApiError, type GameBadge, type GameState, type PlayerCard, type Rarity, type ShopItem } from "./api";
import { t, money, type TKey } from "./i18n";
import { haptic, myPhoto } from "./tg";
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
  for (const f of g.new_frames || []) {
    if (announced.has("fr" + f)) continue;
    announced.add("fr" + f);
    parts.push(t("gNewFrame", { name: frameName(f) }));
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
  kunlik_early: "⚡", author_50: "👥", comeback: "🔄", week_top3: "🏆",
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

// ── 🛍 frames and name emoji (ids are the server's: game.py FRAMES / EARN_FRAMES / EMOJI) ──

/** Sparkles (✦) drawn around a frame, and which frames get orbiting lights or a top mark. */
// keys: frame ids, and p1..p3 (this week's top 3) / u1..u3 (a top 3 university's member, 100+ ball)
const SPARKS: Record<string, number> = { 3: 2, 4: 2, 5: 4, 7: 3, 8: 3, 9: 4, 11: 2, 12: 4, 13: 3, p1: 4, p2: 3, p3: 2, u1: 3, u2: 2, u3: 2 };
const ORBIT = new Set(["9", "12", "p1"]);
const TOP: Record<string, string> = { 9: "👑", 11: "⚔️", 12: "🏆", 13: "⭐", p1: "👑", p2: "🥈", p3: "🥉", u1: "🏛", u2: "🏛", u3: "🏛" };
export const EMOJI_CHAR: Record<number, string> = { 1: "📚", 2: "☕", 3: "🎯", 4: "🚀", 5: "🧠", 6: "⚡", 7: "👑", 8: "🦁", 9: "🐉" };
const FRAME_RARITY: Record<number, Rarity> = { 1: "common", 2: "common", 10: "common", 3: "rare", 4: "rare", 5: "rare",
  6: "epic", 7: "epic", 8: "epic", 9: "legend", 11: "epic", 12: "legend", 13: "epic" };

export const frameName = (f: number) => t(("frame_" + f) as TKey);
export const emojiName = (e: number) => t(("em_" + e) as TKey);

/** On boards only epic and legendary frames (and the top 3 look) in the top 10 move (cheap phones). */
export function boardStill(frame?: number, rank?: number, top3?: boolean): boolean {
  const r = frame ? FRAME_RARITY[frame] : undefined;
  return !(top3 || r === "epic" || r === "legend") || (rank || 99) > 10;
}

/** 🥇 The top 3 look covers the bought frame while it lasts: own place first, then the university's. */
export function lookKey(frame?: number, place?: number, uniPlace?: number): string {
  if (place && place <= 3) return "p" + place;
  if (uniPlace && uniPlace <= 3) return "u" + uniPlace;
  return frame ? String(frame) : "";
}

/** The worn name emoji after a first name; nothing when none. */
export function NameEmoji({ id }: { id?: number }) {
  const c = id ? EMOJI_CHAR[id] : undefined;
  return c ? <span className="nmoji" aria-label={emojiName(id!)}> {c}</span> : null;
}

export function GameAvatar({ letter, level, into, need, frame, size = 56, ring = true, photo, still, uni, place, uniPlace }: {
  letter: string; level?: number; into?: number; need?: number; frame?: number; size?: number; ring?: boolean;
  photo?: string;                       // 🖼 a data URL or Telegram URL; the letter shows until it loads
  still?: boolean;                      // no animation (long boards)
  uni?: string | null;                  // 🏛 university short name, shown by the Universitet frame (10)
  place?: number; uniPlace?: number;    // 🥇 live top 3 (covers the frame)
}) {
  const pct = need ? Math.min(1, Math.max(0, (into || 0) / need)) : 0;
  const showRing = ring && level != null;
  const key = lookKey(frame, place, uniPlace);
  const sparks = key ? SPARKS[key] || 0 : 0;
  return (
    <span className={`gav ${key ? "fr-" + key : ""} ${showRing ? "" : "bare"} ${level != null ? "t-" + tierOf(level) : ""} ${still ? "still" : ""}`}
      style={{ width: size + 22, height: size + 22 }}
      aria-label={level ? `${t("gLevelN", { n: level })} · ${tierName(level)}` : undefined}>
      {showRing && (
        <svg className="ring" viewBox="0 0 36 36" aria-hidden="true">
          <circle cx="18" cy="18" r="17" className="bg" />
          {pct > 0 && <circle cx="18" cy="18" r="17" className="fg" pathLength={100} strokeDasharray={`${pct * 100},100`} />}
        </svg>
      )}
      {!!key && (
        <span className="fx" aria-hidden="true">
          {Array.from({ length: sparks }, (_, i) => <i key={i} className={`sp s${i}`} />)}
          {ORBIT.has(key) && <span className="orbit"><b /><b /></span>}
        </span>
      )}
      <span className="face" style={{ width: size, height: size, fontSize: size * 0.43 }} aria-hidden="true">
        {letter}
        {photo && <img src={photo} alt="" loading="lazy" decoding="async" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
      </span>
      {!!key && TOP[key] && <span className="fx-top" style={{ fontSize: Math.max(12, size * 0.3) }} aria-hidden="true">{TOP[key]}</span>}
      {key === "10" && uni && <span className="fx-uni ellipsis" aria-hidden="true">{uni}</span>}
      {key[0] === "u" && <span className={`fx-uni up-${key}`} aria-hidden="true">#{key.slice(1)}</span>}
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

// ── 🛍 shop: tabs (frames · emoji · earned · useful), rarity sections, a try-on sheet ──

type ShopTab = "frames" | "emoji" | "earn" | "use";
const RARITIES: Rarity[] = ["legend", "epic", "rare", "common"];

function RarityChip({ r, motion }: { r?: Rarity; motion?: boolean }) {
  const k = r || "common";
  return (
    <span className={`rr-chip rr-${k}`}>
      <span aria-hidden="true">{k === "legend" ? "★" : k === "epic" ? "◆" : k === "rare" ? "●" : "○"}</span>
      {t(("rr_" + k) as TKey)}{motion ? ` · ${t(("mv_" + k) as TKey)}` : ""}
    </span>
  );
}

/** A rating row as others will see it: avatar, first name, emoji, university, level. */
function SampleRow({ name, letter, frame, emoji, level, uni, photo, place, uniPlace }: {
  name: string; letter: string; frame?: number; emoji?: number; level: number; uni?: string | null; photo?: string;
  place?: number; uniPlace?: number;
}) {
  return (
    <div className="sh-sample">
      <GameAvatar letter={letter} level={level} frame={frame} size={34} ring={false} photo={photo} uni={uni} place={place} uniPlace={uniPlace} />
      <span className="who">
        <span className="ellipsis nm">{shownName(name)}<NameEmoji id={emoji} /></span>
        <span className="label ellipsis">{uni ? `🏛 ${uni} · ` : ""}{t("gLevelN", { n: level })}</span>
      </span>
    </div>
  );
}

function itemTitle(x: ShopItem): string {
  return x.kind === "emoji" ? emojiName(x.emoji!) : x.kind === "use" ? t("gFreeze") : frameName(x.frame!);
}

export function Shop({ g, letter, name = "" }: { g: GameState; letter: string; name?: string }) {
  const [tab, setTab] = useState<ShopTab>("frames");
  const [open, setOpen] = useState<ShopItem | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const photo = myPhoto();

  const buy = async (item: ShopItem) => {
    setBusy(item.id);
    try {
      await api.buy(item.id);
      haptic.ok();
      toast(t("gBought"), "ok");
      setOpen(null);
      await reloadGame();
    } catch (e) {
      const s = (e as ApiError).status;
      toast(s === 409 ? t("gNoStars") : s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(null);
    }
  };
  const wear = async (item: ShopItem, on: boolean) => {
    setBusy("wear" + item.id);
    try {
      if (item.kind === "emoji") {
        const id = on ? item.emoji! : 0;
        await api.wearEmoji(id);
        patchGame({ emoji: id, shop: g.shop.map((x) => (x.kind === "emoji" ? { ...x, worn: x.emoji === id && id > 0 } : x)) });
      } else {
        const id = on ? item.frame! : 0;
        await api.wearFrame(id);
        patchGame({ frame: id, shop: g.shop.map((x) => (x.frame ? { ...x, worn: x.frame === id && id > 0 } : x)) });
      }
      haptic.tap();
      setOpen(null);
    } catch {
      toast(t("loadError"), "bad");
    } finally {
      setBusy(null);
    }
  };

  const freeze = g.shop.find((x) => x.kind === "use" || x.id === "freeze");
  const sold = g.shop.filter((x) => x.kind === "frame");
  const earn = g.shop.filter((x) => x.kind === "earn");
  const emoji = g.shop.filter((x) => x.kind === "emoji");
  const tabs: [ShopTab, string][] = [["frames", t("shTabFrames")], ["emoji", t("shTabEmoji")], ["earn", "🏅 " + t("shTabEarn")], ["use", t("shTabUse")]];

  const price = (x: ShopItem) => (
    x.worn ? <span className="sh-price worn">{t("shWorn")} ✓</span>
      : x.owned ? <span className="sh-price own">{t("shOwned")}</span>
      : <span className={`sh-price num ${x.can_buy ? "" : "dim"}`}>{money(x.price)} ⭐</span>
  );
  const card = (x: ShopItem, wide = false) => (
    <button key={x.id} className={`sh-card rr-${x.rarity || "common"} ${x.worn ? "on" : ""} ${wide ? "wide" : ""} press`} onClick={() => setOpen(x)}>
      {x.kind === "emoji"
        ? <span className="sh-emoji" aria-hidden="true">{EMOJI_CHAR[x.emoji!]}</span>
        : <GameAvatar letter={letter} frame={x.frame} size={wide ? 56 : 44} ring={false} photo={photo} uni={g.uni} />}
      <span className="sh-tx">
        {wide && <RarityChip r={x.rarity} />}
        <span className="nm">{itemTitle(x)}</span>
        {wide && <span className="label">{t(("mv_" + (x.rarity || "common")) as TKey)}</span>}
      </span>
      {price(x)}
    </button>
  );
  const sections = (items: ShopItem[]) => RARITIES.map((r) => {
    const list = items.filter((x) => (x.rarity || "common") === r);
    if (!list.length) return null;
    const wide = r === "legend" && tab === "frames";
    return (
      <div key={r} className="sh-sec">
        {!wide && <div className="sh-sec-h"><RarityChip r={r} /><span className="line" />{tab === "frames" && <span className="label">{t(("mv_" + r) as TKey)}</span>}</div>}
        <div className={wide ? "sh-wide" : "sh-grid"}>{list.map((x) => card(x, wide))}</div>
      </div>
    );
  });

  return (
    <div className="shop2">
      <div className="sh-look">
        <span className="label">{t("shYouLook")}</span>
        <SampleRow name={name} letter={letter} frame={g.frame} emoji={g.emoji} level={g.level} uni={g.uni} photo={photo}
          place={g.place} uniPlace={g.uni_place} />
        {!!(g.place || g.uni_place) && <span className="label">{t("plCover")}</span>}
      </div>

      <div className="sh-tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>

      {tab === "frames" && sections(sold)}
      {tab === "emoji" && (
        <>
          <p className="label">{t("shEmojiWhere")}</p>
          {sections(emoji)}
        </>
      )}
      {tab === "earn" && (
        <div className="sh-earn">
          <p className="label">{t("shEarnOnly")}</p>
          {earn.map((x) => {
            const pct = x.need ? Math.round(((x.have || 0) / x.need) * 100) : 0;
            return (
              <button key={x.id} className={`sh-lock press ${x.owned ? "got" : ""} rr-${x.rarity}`} onClick={() => setOpen(x)}>
                <GameAvatar letter={letter} frame={x.frame} size={44} ring={false} photo={photo} still={!x.owned} />
                <span className="sh-tx">
                  <span className="nm">{frameName(x.frame!)}</span>
                  <span className="label">{t(("how_" + x.frame) as TKey)}</span>
                  {x.owned
                    ? <span className="ok">✓ {x.worn ? t("shWorn") : t("shGot")}</span>
                    : x.closed ? <span className="dim">{t("shClosed")}</span>
                    : (x.need || 0) > 1 && (
                      <span className="sh-bar"><span className="track"><span className="fill" style={{ width: pct + "%" }} /></span>
                        <span className="num">{x.have}/{x.need}</span></span>
                    )}
                </span>
              </button>
            );
          })}
        </div>
      )}
      {tab === "use" && freeze && (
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

      {open && (
        <ItemSheet item={open} g={g} letter={letter} name={name} photo={photo} busy={busy}
          onClose={() => setOpen(null)} onBuy={() => buy(open)} onWear={(on) => wear(open, on)} />
      )}
    </div>
  );
}

/** Try an item on: big preview on your own photo, how a rating row looks with it, then buy or wear. */
function ItemSheet({ item, g, letter, name, photo, busy, onClose, onBuy, onWear }: {
  item: ShopItem; g: GameState; letter: string; name: string; photo?: string; busy: string | null;
  onClose: () => void; onBuy: () => void; onWear: (on: boolean) => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const isEmoji = item.kind === "emoji";
  const frame = isEmoji ? g.frame : item.frame;
  const emoji = isEmoji ? item.emoji : g.emoji;
  const short = Math.max(0, item.price - g.stars);
  const working = busy !== null;
  // a portal: the profile page animates its children, which would trap a fixed sheet under the tab bar
  return createPortal(
    <div className="sheet-wrap" role="dialog" aria-modal="true" aria-label={itemTitle(item)} onClick={onClose}>
      <div className="sheet sh-sheet" onClick={(e) => e.stopPropagation()}>
        <span className="grab" aria-hidden="true" />
        <RarityChip r={item.rarity} motion={!isEmoji} />
        <div className={`sh-hero rr-${item.rarity || "common"}`}>
          {isEmoji
            ? <span className="sh-emoji big" aria-hidden="true">{EMOJI_CHAR[item.emoji!]}</span>
            : <GameAvatar letter={letter} frame={item.frame} size={112} ring={false} photo={photo} uni={g.uni} still={item.kind === "earn" && !item.owned} />}
        </div>
        <h2>{itemTitle(item)}</h2>
        {item.kind === "earn" && <p className="dim" style={{ textAlign: "center" }}>{t(("how_" + item.frame) as TKey)}</p>}
        <SampleRow name={name} letter={letter} frame={frame} emoji={emoji} level={g.level} uni={g.uni} photo={photo} />
        <div className="sh-where">
          <span>🏆 {t("shOnBoard")}</span><span>🏛 {t("shOnOtm")}</span><span>🪪 {t("shOnCard")}</span>
        </div>
        {item.owned ? (
          <button className="btn btn-primary press" disabled={working} onClick={() => onWear(!item.worn)}>
            {busy === "wear" + item.id ? <Spinner /> : item.worn ? t("gTakeOff") : t("gWear")}
          </button>
        ) : item.kind === "earn" ? (
          <button className="btn btn-secondary" disabled>{item.closed ? t("shClosed") : `🔒 ${item.have || 0}/${item.need}`}</button>
        ) : item.can_buy ? (
          <button className="btn btn-primary press num" disabled={working} onClick={onBuy}>
            {busy === item.id ? <Spinner /> : t("shBuyFor", { n: money(item.price) })}
          </button>
        ) : (
          <>
            <button className="btn btn-secondary num" disabled>🔒 {t("shNeedMore", { n: money(short) })}</button>
            <p className="label" style={{ textAlign: "center" }}>{t("shEarnHint")}</p>
          </>
        )}
      </div>
    </div>,
    document.body,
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
              <GameAvatar letter={initial(c.first_name)} level={c.level} into={c.into} need={c.need} frame={c.frame} size={84}
                place={c.place} uniPlace={c.uni_place} />
              <h2 className="ellipsis">{shownName(c.first_name)}<NameEmoji id={c.emoji} />{c.is_me ? ` (${t("lbYou")})` : ""}</h2>
              <span className={`pc-tier t-${tierOf(c.level)}`}>{t("gLevelN", { n: c.level })} · {tierName(c.level)}</span>
              <span className="dim num">#{c.rank} · {ball ? t("ballN", { n: c.correct }) : t("correctN", { n: c.correct })}</span>
              {c.place ? <span className={`pc-frame top-p${c.place}`}>{t("plTop", { n: c.place })}</span>
                : c.uni_place ? <span className={`pc-frame top-p${c.uni_place}`}>{t("plUniTop", { n: c.uni_place })}</span>
                : c.frame > 0 && <span className={`pc-frame rr-${FRAME_RARITY[c.frame] || "common"}`}>{frameName(c.frame)}</span>}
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
