import { useEffect, useState } from "react";
import { api, ApiError, type Plan, type PremiumState, type WeekPlan } from "../api";
import { t, money, shortDate, type TKey } from "../i18n";
import { BOT_USERNAME, haptic, openTelegram } from "../tg";
import { Spinner } from "../ui";

const BENEFITS: [string, TKey][] = [
  ["📚", "bQuestions"], ["🎁", "bDaily"], ["⚡", "bFast"], ["🚫", "bNoAds"], ["💬", "bSupport"], ["⚙️", "bAdvanced"],
];

/** 💎 Plans are shown here; paying happens in the bot (card or Stars), which prices the
 *  plan itself from t.me/<bot>?start=premium_<plan>. */
export default function Premium() {
  const [data, setData] = useState<(PremiumState & { plans: Plan[]; week?: WeekPlan | null }) | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pick, setPick] = useState<Plan["key"] | WeekPlan["key"]>("6_months");

  const load = () => {
    setErr(null);
    api.premium().then((d) => {
      setData(d);
      const best = d.plans.find((p) => p.best);
      if (best) setPick(best.key);
    }).catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);

  const pay = () => {
    haptic.tap();
    openTelegram(`https://t.me/${BOT_USERNAME}?start=premium_${pick}`);
  };

  return (
    <div className="page stagger">
      <section className="prem-hero">
        <span className="art" aria-hidden="true">💎</span>
        <h1>{t("premiumTitle")}</h1>
        <p>{t("premiumSub")}</p>
        {data?.active && data.end && (
          <span className="state">✓ {t("premiumActive", { date: shortDate(data.end) })}</span>
        )}
      </section>

      {data?.active && (
        <p className="note" style={{ marginTop: -8 }}>{t("premiumDailyLeft", { n: data.daily_left })}</p>
      )}

      <div className="benefits">
        {BENEFITS.map(([e, k]) => (
          <div key={k} className="benefit"><span className="e" aria-hidden="true">{e}</span>{t(k)}</div>
        ))}
      </div>

      <section style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <div className="section-title"><h2>{t("choosePlan")}</h2></div>
        {err && (
          <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span style={{ flex: 1 }} className="dim">{err}</span>
            <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
          </div>
        )}
        {!data && !err && <div className="empty"><Spinner /></div>}
        {data && (
          <div className="plans" role="radiogroup" aria-label={t("choosePlan")}>
            {data.plans.map((p) => (
              <button key={p.key} className="plan" role="radio" aria-checked={pick === p.key} aria-pressed={pick === p.key}
                onClick={() => { haptic.select(); setPick(p.key); }}>
                {p.discount_pct > 0 && (
                  <span className={`off ${p.best ? "best" : ""}`}>{p.best ? `${t("bestValue")} · ` : ""}−{p.discount_pct}%</span>
                )}
                <span className="radio" aria-hidden="true" />
                <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
                  <span className="name">{t(`plan_${p.key}` as TKey)}</span>
                  <span className="per">{t("perMonth", { p: money(p.per_month_uzs) })}</span>
                </span>
                <span className="price">
                  <b className="num">{money(p.price_uzs)} {t("sum")}</b>
                  {p.full_uzs > p.price_uzs && <s className="num">{money(p.full_uzs)}</s>}
                </span>
              </button>
            ))}
            {data.week && (
              <button className="plan plan-week" role="radio" aria-checked={pick === data.week.key} aria-pressed={pick === data.week.key}
                onClick={() => { haptic.select(); setPick(data.week!.key); }}>
                <span className="off try">{t("weekTry")}</span>
                <span className="radio" aria-hidden="true" />
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                  <span className="name">{t("plan_1_week")}</span>
                  <span className="per">{t("weekSub", { n: data.week.days })}</span>
                </span>
                <span className="price"><b className="num">{money(data.week.price_uzs)} {t("sum")}</b></span>
              </button>
            )}
          </div>
        )}
      </section>

      {data && (
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <button className="btn btn-primary btn-lg btn-block" onClick={pay}>
            💎 {data.active ? t("extend") : t("payInBot")}
          </button>
          <p className="note">{t("payNote")}</p>
        </div>
      )}
    </div>
  );
}
