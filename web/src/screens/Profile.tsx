import { useEffect, useState } from "react";
import { api, ApiError, type LeaderRow, type Me, type Profile as P } from "../api";
import { t, money, shortDate } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, openTelegram } from "../tg";
import { Icon, Spinner } from "../ui";
import { BadgeGrid, BallMeter, GameAvatar, GiftSheet, PlayerSheet, PrivacyRow, RemindRow, Shop, useGame } from "../game";

const MEDALS = ["🥇", "🥈", "🥉"];

// Sunday first, like Date.getDay(). Own names: webviews often lack Uzbek locale data.
const DAYS: Record<string, string[]> = {
  uz: ["Ya", "Du", "Se", "Ch", "Pa", "Ju", "Sh"],
  ru: ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"],
  en: ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"],
};

function weekday(iso: string): string {
  const names = DAYS[document.documentElement.lang] || DAYS.uz;
  return names[new Date(iso + "T12:00:00").getDay()];
}

/** 👤 Profile: 🔥 streak, lifetime stats, 🏆 this week's board, Premium and invite. */
export default function Profile({ me }: { me: Me }) {
  const [p, setP] = useState<P | null>(null);
  const [board, setBoard] = useState<LeaderRow[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const g = useGame();
  const [giftOpen, setGiftOpen] = useState(false);
  const [card, setCard] = useState<{ pos: number; name: string } | null>(null);

  const loadBoard = () => { api.leaderboard().then((b) => setBoard(b.rows)).catch(() => setBoard([])); };
  const load = () => {
    setErr(null);
    api.profile().then(setP).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
    loadBoard();
  };
  useEffect(load, []);

  const invite = () => {
    const link = `https://t.me/${BOT_USERNAME}?start=ref_${me.id}`;
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(t("inviteText"))}`);
  };

  const streak = g?.streak ?? p?.streak;      // the game's copy knows 🧊 frozen days
  const today = streak?.week[streak.week.length - 1]?.day;
  const letter = (me.first_name || "?")[0].toUpperCase();
  const earned = g ? g.badges.filter((b) => b.earned).length : 0;

  return (
    <div className="page stagger">
      <header className="hello">
        {g ? <GameAvatar letter={letter} level={g.level} into={g.into} need={g.need} frame={g.frame} />
          : <span className="avatar" aria-hidden="true">{letter}</span>}
        <div className="hello-text">
          <span className="hello-hi">{t("profile")}</span>
          <h1 className="hello-name ellipsis">{me.first_name || "—"}</h1>
        </div>
        <span className="balance num">{money(p?.balance_uzs ?? me.balance_uzs)}</span>
      </header>

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!p && !err && <div className="empty"><Spinner /></div>}

      {p && streak && (
        <section className="streak-card" aria-label={t("streak")}>
          <div className="big">
            <span className="fl" aria-hidden="true">🔥</span>
            <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="n num">{t("streakDays", { n: streak.current })}</span>
              <span className="sub">{t("streak")} · {t("bestN", { n: streak.best })}</span>
            </span>
          </div>
          <div className="week">
            {streak.week.map((d) => (
              <span key={d.day} className="d">
                <span className={`dot ${d.active ? "on" : ""} ${d.frozen ? "ice" : ""} ${d.day === today ? "today" : ""}`}
                  aria-label={d.day + (d.active ? " ✓" : d.frozen ? " " + t("gFrozenDay") : "")}>
                  {d.active ? "🔥" : d.frozen ? "🧊" : ""}
                </span>
                {weekday(d.day)}
              </span>
            ))}
          </div>
          <span className="sub">
            {streak.today ? `✓ ${t("streakDone")}` : streak.current ? t("streakKeep") : t("streakStart")}
            {g && g.freezes > 0 ? ` · 🧊 ${g.freezes}` : ""}
          </span>
        </section>
      )}

      {g && (
        <section className="lvl-card" aria-label={t("gLevelN", { n: g.level })}>
          <div className="top">
            <span className="big num">{t("gLv")} {g.level}</span>
            <span className="stars num">⭐ {money(g.stars)}</span>
          </div>
          <div className="track" role="progressbar" aria-valuemin={0} aria-valuemax={g.need} aria-valuenow={g.into}>
            <span className="fill" style={{ width: (g.need ? (g.into / g.need) * 100 : 0) + "%" }} />
          </div>
          <div className="foot">
            <span className="num">{t("gXpOf", { a: g.into, b: g.need })}</span>
            <span>{t("gToNext", { n: Math.max(0, g.need - g.into) })}</span>
          </div>
          {g.phase2 && g.ball_cap != null && (
            <button className="p2-lvl-ball" onClick={() => go({ name: "otm" })}><BallMeter today={g.ball_today || 0} cap={g.ball_cap} /></button>
          )}
          <span className="note">{t("gStarsNote")}</span>
          {!g.gift.claimed_today && (
            <button className="btn btn-primary press" onClick={() => setGiftOpen(true)}>🎁 {t("gGiftOpen")}</button>
          )}
        </section>
      )}
      {g && giftOpen && <GiftSheet g={g} onClose={() => setGiftOpen(false)} />}

      {p && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="section-title"><h2>{t("stats")}</h2></div>
          <div className="stat-grid">
            <div className="stat"><span className="v num">{money(p.totals.answered)}</span><span className="k">{t("statsAnswered")}</span></div>
            <div className="stat"><span className="v num" style={{ color: "var(--green)" }}>{p.totals.accuracy == null ? "—" : p.totals.accuracy + "%"}</span><span className="k">{t("statsAccuracy")}</span></div>
            <div className="stat"><span className="v num">{p.totals.attempts}</span><span className="k">{t("statsQuizzes")}</span></div>
            <div className="stat"><span className="v num">{p.totals.created}</span><span className="k">{t("statsCreated")}</span></div>
          </div>
        </section>
      )}

      {g && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }} id="badges">
          <div className="section-title">
            <h2>🏅 {t("gBadges")}</h2>
            <span className="label num">{earned} / {g.badges.length}</span>
          </div>
          <BadgeGrid badges={g.badges} />
        </section>
      )}

      <section style={{ display: "flex", flexDirection: "column", gap: 12 }} id="leaderboard">
        <div className="section-title">
          <h2>🏆 {t("leaderboard")}</h2>
        </div>
        <span className="label" style={{ marginTop: -6 }}>{t("lbNote")}</span>
        {board === null && <div className="empty"><Spinner /></div>}
        {board && board.length === 0 && <p className="empty">{t("lbEmpty")}</p>}
        {board && board.length > 0 && (
          <div className="lb">
            {board.map((r, i) => (
              <div key={i}>
                {i > 0 && r.rank > board[i - 1].rank + 1 && <div className="lb-gap" aria-hidden="true">···</div>}
                {(() => {
                  const inner = (
                    <>
                      <span className={`r num ${r.rank <= 3 ? "medal" : ""}`}>{r.rank <= 3 ? MEDALS[r.rank - 1] : r.rank}</span>
                      {r.level != null && (
                        <GameAvatar letter={(r.first_name || "?")[0].toUpperCase()} level={r.level} frame={r.frame} size={34} ring={false} />
                      )}
                      <span className="who ellipsis">{r.first_name}{r.is_me ? ` (${t("lbYou")})` : ""}</span>
                      <span className="sc num">{t("correctN", { n: r.correct })}</span>
                      {r.can_open && <span className="muted" aria-hidden="true"><Icon name="chevron" /></span>}
                    </>
                  );
                  return r.can_open && r.pos != null ? (
                    <button className={`lb-row tap ${r.is_me ? "me" : ""}`} onClick={() => setCard({ pos: r.pos!, name: r.first_name })}>{inner}</button>
                  ) : (
                    <div className={`lb-row ${r.is_me ? "me" : ""}`}>{inner}</div>
                  );
                })()}
              </div>
            ))}
          </div>
        )}
      </section>

      {g && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }} id="shop">
          <div className="section-title">
            <h2>🛍️ {t("gShop")}</h2>
            <span className="label num">⭐ {money(g.stars)}</span>
          </div>
          <Shop g={g} letter={letter} />
        </section>
      )}
      {g && <PrivacyRow g={g} />}
      {g?.phase2 && <RemindRow g={g} />}
      {card && <PlayerSheet pos={card.pos} name={card.name} onClose={() => setCard(null)} onStale={loadBoard} />}

      {p && (
        <button className="row-link" onClick={() => go({ name: "premium" })}>
          <span className="badge honey"><Icon name="gem" /></span>
          <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
            <span style={{ fontWeight: 900 }}>{p.premium.active ? t("premium") : t("freePlan")}</span>
            <span className="label">{p.premium.active && p.premium.end ? t("premiumActive", { date: shortDate(p.premium.end) }) : t("getPremium")}</span>
          </span>
          <span className="muted"><Icon name="chevron" /></span>
        </button>
      )}

      <button className="row-link" onClick={invite}>
        <span className="badge green"><Icon name="users" /></span>
        <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
          <span style={{ fontWeight: 900 }}>{t("invite")}</span>
          <span className="label">{t("inviteSub")}</span>
        </span>
        <span className="muted"><Icon name="send" /></span>
      </button>
    </div>
  );
}
