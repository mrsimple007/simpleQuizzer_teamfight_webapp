import { useEffect, useRef, useState } from "react";
import {
  api, ApiError,
  type AttCategory, type AttGroup, type AttNext, type AttOverview, type AttPart, type AttResult, type AttSection,
} from "../api";
import { getLang, money, t, type TKey } from "../i18n";
import { go } from "../router";
import { BOT_USERNAME, confirmDialog, haptic, openTelegram, tg } from "../tg";
import { Icon, Spinner, toast } from "../ui";

/** 🎓 Teacher attestation (bot repo ADR 0025): subject -> category -> section, the bot makes the
 *  test (first one free, same price as the chat), the app's player runs it, the result screen
 *  shows the score out of 100 and what it means for the category (AttScore below).
 *  Styles: .att-* in styles.css. */

const POLL_MS = 2000;
const GIVE_UP_MS = 150_000;
const SCALE = [55, 60, 70, 80];
const THRESHOLDS: Record<AttCategory, number[]> = { oliy: [80], birinchi: [70, 80], ikkinchi: [60, 70], mutaxassis: [55, 60] };
const CATS: AttCategory[] = ["oliy", "birinchi", "ikkinchi", "mutaxassis"];
const SEC_ORDER: AttSection[] = ["mock", "subject", "standard", "pedagogy"];
const SEC_ICON: Record<AttSection, string> = { mock: "🎓", subject: "📘", standard: "📜", pedagogy: "🧑‍🏫" };
const SUBJECT_ICON: Record<string, string> = {
  math: "📐", ona: "📖", eng: "🇬🇧", rus: "🔤", hist: "🏛", bio: "🧬", chem: "⚗️", phys: "🔭",
  geo: "🌍", info: "💻", prim: "✏️", huquq: "⚖️",
  jt: "⚽", mus: "🎵", art: "🎨", tex: "🛠", iqt: "💰", chqbt: "🎖", davlat: "🇺🇿", ruschet: "🗣",
  nem: "🇩🇪", fra: "🇫🇷", psix: "🧠", defekt: "🧩", mtt: "🧸",
  mttdir: "📋", mttpsix: "💭", mttdef: "🤝", mttlogo: "👄", mttjt: "🤸", mttmus: "🎶",
};

export const catName = (c: AttCategory) => t(`attCat_${c}` as TKey);
export const secName = (s: AttSection) => t(`attSec_${s}` as TKey);
export const verdictText = (v: string | null) => (v ? t(`attV_${v}` as TKey) : "");
export const nextText = (n: AttNext | null) =>
  n && n.gap > 0 ? t("attNext", { goal: t(`attG_${n.verdict}` as TKey), gap: n.gap }) : "";
export const tone = (v: string | null) =>
  !v ? "keep" : v.startsWith("up") ? "up" : v.startsWith("keep") ? "keep" : v === "fail" ? "fail" : "down";

type Gen = { section: AttSection; n: number; price: number; started: number };

export default function Attestation({ s, c }: { s?: string; c?: string }) {
  const [data, setData] = useState<AttOverview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [subject, setSubject] = useState<string | null>(null);
  const [category, setCategory] = useState<AttCategory | null>(null);
  const [gen, setGen] = useState<Gen | null>(null);
  const [slow, setSlow] = useState(false);
  const [fail, setFail] = useState<{ text: string; topUp?: boolean; pack?: boolean } | null>(null);
  const [buying, setBuying] = useState(false);
  const alive = useRef(true);
  const stepRef = useRef<HTMLDivElement>(null);
  useEffect(() => () => { alive.current = false; }, []);

  const load = () => {
    setErr(null);
    api.att()
      .then((d) => {
        setData(d);
        if (s && d.subjects.some((x) => x.key === s)) {
          setSubject(s);
          if (c && (CATS as string[]).includes(c)) setCategory(c as AttCategory);
        }
      })
      .catch((e: ApiError) => setErr(e.status === 409 ? t("startBotFirst") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);

  const name = (key: string) => {
    const x = data?.subjects.find((y) => y.key === key);
    return x ? x[getLang()] : key;
  };
  const scrollToSteps = () => setTimeout(() => stepRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);

  const pickSubject = (k: string) => { haptic.select(); setSubject(k); scrollToSteps(); };
  const pickCategory = (k: AttCategory) => { haptic.select(); setCategory(k); scrollToSteps(); };
  const resume = () => {
    if (!data?.profile) return;
    haptic.select();
    setSubject(data.profile.subject);
    setCategory(data.profile.category);
    scrollToSteps();
  };

  const free = !!data && (data.free_first || data.daily_left > 0);
  const credits = data?.pack?.credits ?? 0;
  const covered = free || credits > 0;           // the bot's order: free first test, Premium's daily one, the pack
  const priceLabel = (p: number) => (data?.free_first ? t("attFree") : data && data.daily_left > 0 ? t("attDailyFree")
    : credits > 0 ? t("attFromPack") : t("attPrice", { p: money(p) }));
  const short = (p: number) => ({ text: t("errInsufficient", { p: money(p) }), topUp: true, pack: !!data?.pack });

  const follow = async (jobId: string, price: number) => {
    const started = Date.now();
    while (alive.current) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      if (!alive.current) return;
      if (Date.now() - started > GIVE_UP_MS) { setSlow(true); return; }
      try {
        const job = await api.job(jobId);
        if (job.status === "done" && job.quiz_id) {
          haptic.ok();
          go({ name: "quiz", id: job.quiz_id }, true);
          return;
        }
        if (job.status === "failed") {
          haptic.bad();
          setGen(null);
          setFail(job.error === "insufficient_balance" ? short(price)
            : { text: t("attGenFail") });
          return;
        }
      } catch { /* a missed poll is fine */ }
    }
  };

  const start = async (section: AttSection) => {
    if (!data || !subject || !category || gen) return;
    const sec = data.sections.find((x) => x.key === section)!;
    if (!covered) {
      const pk = data.pack;
      if (pk?.intent && data.balance_uzs >= pk.price_uzs) {      // chosen at the paywall: the bot buys it now
        if (!(await confirmDialog(t("attPackAuto", { p: money(pk.price_uzs), n: pk.tests })))) return;
      } else if (data.balance_uzs < sec.price_uzs) {
        haptic.bad();
        setFail(short(sec.price_uzs));
        return;
      } else if (!(await confirmDialog(t("attPayConfirm", { p: money(sec.price_uzs) })))) return;
    }
    haptic.select();
    setFail(null);
    setSlow(false);
    try {
      const { job_id } = await api.attJob({ subject, category, section });
      setGen({ section, n: sec.n, price: sec.price_uzs, started: Date.now() });
      follow(job_id, sec.price_uzs);
    } catch (e) {
      const status = (e as ApiError).status;
      haptic.bad();
      setFail(status === 402 ? short(sec.price_uzs)
        : status === 429 ? { text: t("errBusy") }
        : status === 409 ? { text: t("startBotFirst") }
        : status === 0 ? { text: t("offline") }
        : { text: t("errGeneration") });
    }
  };

  const buyPack = async () => {
    if (buying) return;
    setBuying(true);
    try {
      const r = await api.attPack();
      if (r.ok) {
        haptic.ok();
        toast(t("attPackBought", { n: r.credits }), "ok");
        setFail(null);
        load();
      } else {
        haptic.bad();
        setFail({ text: t("attPackShort", { b: money(r.balance_uzs), need: money(r.need_uzs) }), topUp: true });
      }
    } catch (e) {
      haptic.bad();
      toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBuying(false);
    }
  };

  const topUp = () => {
    openTelegram(`https://t.me/${BOT_USERNAME}?start=topup`);
    if (tg?.initData) setTimeout(() => tg?.close(), 300);
  };

  if (gen) return <Generating gen={gen} slow={slow} title={`${name(subject!)} · ${secName(gen.section)}`} onBack={() => go({ name: "library" }, true)} />;

  const step = !subject ? 1 : !category ? 2 : 3;
  const best = data?.progress.groups.filter((g) => g.section === "mock").reduce((m, g) => Math.max(m, g.best), -1) ?? -1;

  return (
    <div className="page att stagger">
      <section className="att-hero">
        <div className="att-brand"><img src={`${import.meta.env.BASE_URL}brand/badge.png`} alt="" />SimpleQuizzer</div>
        <div className="att-hero-top">
          <span className="att-cap" aria-hidden="true">🎓</span>
          <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
            <h1 className="att-h1">{t("attTitle")}</h1>
            <span className="att-hero-sub">{t("attSub")}</span>
          </div>
        </div>
        <ExamBar />
        <div className="att-hero-foot">
          <b className="num">{t("attExamLine")}</b>
          {data?.free_first && <span className="att-free">{t("attFreeFirst")}</span>}
          {!data?.free_first && credits > 0 && <span className="att-free">{t("attPackLeft", { n: credits })}</span>}
        </div>
        {best >= 0 && <span className="att-hero-best">{t("attBestLine", { n: best })}</span>}
      </section>

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!data && !err && <div className="empty"><Spinner /></div>}

      {data && (
        <>
          {data.profile && step === 1 && (
            <button className="att-resume press" onClick={resume}>
              <span className="e" aria-hidden="true">{SUBJECT_ICON[data.profile.subject] || "📘"}</span>
              <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
                <b>{t("attContinue")}</b>
                <span className="ellipsis">{name(data.profile.subject)} · {catName(data.profile.category)}</span>
              </span>
              <Icon name="chevron" />
            </button>
          )}

          <div ref={stepRef} className="att-steps" aria-label={t("attStepN", { n: step })}>
            {[1, 2, 3].map((i) => <span key={i} className={i < step ? "done" : i === step ? "on" : ""} />)}
          </div>

          {step > 1 && (
            <div className="att-picked">
              <button className="press" onClick={() => { haptic.select(); setSubject(null); setCategory(null); }}>
                <span aria-hidden="true">{SUBJECT_ICON[subject!] || "📘"}</span>{name(subject!)}<Icon name="pen" size={14} />
              </button>
              {category && (
                <button className="press" onClick={() => { haptic.select(); setCategory(null); }}>
                  {catName(category)}<Icon name="pen" size={14} />
                </button>
              )}
            </div>
          )}

          {step === 1 && (
            <section className="att-block">
              <StepHead n={1} title={t("attStep1")} />
              <div className="att-subjects">
                {data.subjects.map((x, i) => (
                  <button key={x.key} className="att-subj press" style={{ animationDelay: `${i * 25}ms` }} onClick={() => pickSubject(x.key)}>
                    <span className="e" aria-hidden="true">{SUBJECT_ICON[x.key] || "📘"}</span>
                    <span className="n">{x[getLang()]}</span>
                  </button>
                ))}
              </div>
            </section>
          )}

          {step === 2 && (
            <section className="att-block">
              <StepHead n={2} title={t("attStep2")} sub={t("attStep2Sub")} />
              <div className="att-cats">
                {CATS.map((k) => (
                  <button key={k} className={`att-cat press ${k}`} onClick={() => pickCategory(k)}>
                    <span className="n">{catName(k)}</span>
                    <span className="h">{t(`attCatHint_${k}` as TKey)}</span>
                    <Icon name="chevron" />
                  </button>
                ))}
              </div>
            </section>
          )}

          {step === 3 && (
            <section className="att-block">
              <StepHead n={3} title={t("attStep3")} />
              {SEC_ORDER.map((key) => {
                const sec = data.sections.find((x) => x.key === key);
                if (!sec) return null;
                const minutes = Math.round((sec.n * sec.seconds) / 60);
                const g = data.progress.groups.find((x) => x.subject === subject && x.section === key);
                if (key === "mock") {
                  return (
                    <div key={key} className="att-mock">
                      <span className="att-tag">{t("attRecommended")}</span>
                      <div className="att-mock-top">
                        <span className="e" aria-hidden="true">{SEC_ICON.mock}</span>
                        <div style={{ minWidth: 0 }}>
                          <b className="t">{secName("mock")}</b>
                          <span className="s">{t("attSecSub_mock")}</span>
                        </div>
                      </div>
                      <div className="att-chips">
                        <span>{t("attQ", { n: sec.n })}</span><span>{t("attMin", { n: minutes })}</span><span>{t("attPts", { n: sec.points })}</span>
                        {g && <span className="best">{t("attBest", { n: g.best })}</span>}
                      </div>
                      <button className="btn btn-lg btn-block att-go" onClick={() => start(key)}>
                        {t("attStart")}<span className="att-price">{priceLabel(sec.price_uzs)}</span>
                      </button>
                    </div>
                  );
                }
                return (
                  <button key={key} className="att-sec press" onClick={() => start(key)}>
                    <span className="e" aria-hidden="true">{SEC_ICON[key]}</span>
                    <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
                      <b>{secName(key)}</b>
                      <span className="s">{t("attSecSub_" + key as TKey)}</span>
                      <span className="m">{t("attQ", { n: sec.n })} · {t("attMin", { n: minutes })}{g ? ` · ${t("attBest", { n: g.best })}` : ""}</span>
                    </span>
                    <span className={`att-price ${covered ? "free" : ""}`}>{priceLabel(sec.price_uzs)}</span>
                  </button>
                );
              })}
            </section>
          )}

          {fail && (
            <div className="att-fail" role="alert">
              <Icon name="alert" />
              <span style={{ flex: 1 }}>{fail.text}</span>
              {fail.pack && data.pack && (
                <div className="att-fail-pack">
                  <span>{t("attPackLine", { n: data.pack.tests, p: money(data.pack.price_uzs), each: money(data.pack.each_uzs),
                    one: money(Math.min(...data.sections.map((x) => x.price_uzs))) })}</span>
                  <button className="btn btn-primary" onClick={buyPack} disabled={buying}>
                    {buying ? <Spinner /> : t("attPackBuy", { p: money(data.pack.price_uzs) })}
                  </button>
                </div>
              )}
              {fail.topUp && <button className="btn btn-secondary" onClick={topUp}>{t("topUp")}</button>}
            </div>
          )}

          <section className="att-block" id="att-my">
            <div className="section-title">
              <h2>{t("attMy")}</h2>
              {data.progress.tests > 0 && <span className="label">{t("attTestsN", { n: data.progress.tests })}</span>}
            </div>
            {!data.progress.groups.length && <p className="att-empty">{t("attMyEmpty")}</p>}
            {data.progress.groups.map((g) => <GroupCard key={`${g.subject}/${g.section}`} g={g} name={name(g.subject)} category={data.profile?.category ?? null} />)}
          </section>
        </>
      )}
    </div>
  );
}

function StepHead({ n, title, sub }: { n: number; title: string; sub?: string }) {
  return (
    <div className="att-step-head">
      <span className="att-step-n num">{t("attStepN", { n })}</span>
      <h2>{title}</h2>
      {sub && <span className="label">{sub}</span>}
    </div>
  );
}

/** The real exam: 35 subject + 5 standard + 10 pedagogy questions = 100 points. */
function ExamBar() {
  const parts: { key: AttPart; n: number }[] = [{ key: "subject", n: 35 }, { key: "standard", n: 5 }, { key: "pedagogy", n: 10 }];
  return (
    <div className="att-exam">
      <div className="att-exam-bar" aria-hidden="true">
        {parts.map((p) => <span key={p.key} className={p.key} style={{ flexGrow: p.n }} />)}
      </div>
      <div className="att-exam-legend">
        {parts.map((p) => (
          <span key={p.key} className={p.key}>
            <i aria-hidden="true" />
            <b>{secName(p.key)}</b>
            <span className="num">{t("attQ", { n: p.n })} · {t("attPts", { n: p.n * 2 })}</span>
          </span>
        ))}
      </div>
    </div>
  );
}

/** 0–100 with the decree's thresholds; the user's category's ones are bright. */
export function ScoreScale({ score, category }: { score: number; category: AttCategory | null }) {
  const mine = category ? THRESHOLDS[category] : [];
  return (
    <div className="att-scale" role="img" aria-label={t("attYou", { n: score })}>
      <div className="att-scale-track">
        <span className="fill" style={{ width: `${score}%` }} />
        {SCALE.map((v) => <i key={v} className={mine.includes(v) ? "mine" : ""} style={{ left: `${v}%` }} />)}
        <span className="dot" style={{ left: `${score}%` }}><b className="num">{score}</b></span>
      </div>
      <div className="att-scale-labels">
        {SCALE.map((v, i) => (
          <span key={v} className={`${mine.includes(v) ? "mine" : ""} ${i % 2 ? "low" : ""}`} style={{ left: `${v}%` }}>
            <b className="num">{v}</b>{t(`attSc${v}` as TKey)}
          </span>
        ))}
      </div>
    </div>
  );
}

function Trend({ scores }: { scores: number[] }) {
  if (scores.length < 2) return null;
  return (
    <span className="att-trend" aria-hidden="true">
      {scores.map((v, i) => <i key={i} style={{ height: `${Math.max(8, v)}%` }} className={i === scores.length - 1 ? "last" : ""} />)}
    </span>
  );
}

function GroupCard({ g, name, category }: { g: AttGroup; name: string; category: AttCategory | null }) {
  const nt = nextText(g.next);
  return (
    <div className={`att-group ${tone(g.verdict)}`}>
      <div className="att-group-top">
        <div style={{ minWidth: 0, flex: 1 }}>
          <b className="ellipsis" style={{ display: "block" }}>{name}</b>
          <span className="s">{secName(g.section)} · {t("attTestsN", { n: g.tests })} · {t("attBest", { n: g.best })}</span>
        </div>
        <Trend scores={g.trend} />
        <div className="att-group-score">
          <b className="num">{g.last}</b>
          <span>{t("attLast")}</span>
        </div>
      </div>
      <ScoreScale score={g.last} category={category} />
      {g.verdict && <span className="att-verdict">{verdictText(g.verdict)}</span>}
      {nt && <span className="att-next">{nt}</span>}
    </div>
  );
}

function Generating({ gen, slow, title, onBack }: { gen: Gen; slow: boolean; title: string; onBack: () => void }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, []);
  const expect = gen.section === "mock" ? 55_000 : 30_000;
  const x = (now - gen.started) / expect;
  const pct = Math.min(94, Math.round(100 * (1 - Math.exp(-2.2 * x))));   // eases in, never claims 100 early
  const stepAt = [0, 0.45, 0.8];
  return (
    <div className="screen att-gen">
      <main className="screen-body att-gen-body">
        <div className="att-orbit" aria-hidden="true">
          <span className="core">{SEC_ICON[gen.section]}</span>
          <i /><i /><i />
        </div>
        <h1 className="att-h1" style={{ textAlign: "center" }}>{t("attGen")}</h1>
        <span className="att-gen-title ellipsis">{title}</span>
        <p className="att-gen-sub">{gen.section === "mock" ? t("attGenMockSub") : t("attGenSub", { n: gen.n })}</p>
        <div className="att-gen-bar" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <span style={{ width: `${pct}%` }} />
        </div>
        <ol className="att-gen-steps">
          {(["attGen1", "attGen2", "attGen3"] as TKey[]).map((k, i) => {
            const on = x >= stepAt[i];
            const done = i < 2 ? x >= stepAt[i + 1] : false;
            return (
              <li key={k} className={done ? "done" : on ? "on" : ""}>
                <span className="b">{done ? <Icon name="check" size={14} /> : on ? <Spinner /> : i + 1}</span>{t(k)}
              </li>
            );
          })}
        </ol>
        {slow && (
          <div className="att-gen-slow">
            <span>{t("attGenSlow")}</span>
            <button className="btn btn-secondary" onClick={onBack}>{t("backToLibrary")}</button>
          </div>
        )}
      </main>
    </div>
  );
}

/** The result screen's block for an attestation test: /100, verdict, scale, next goal, mock parts. */
export function AttScore({ a }: { a: AttResult }) {
  const nt = nextText(a.next);
  const parts: AttPart[] = ["subject", "standard", "pedagogy"];
  return (
    <section className={`att-score ${tone(a.verdict)}`}>
      <div className="att-score-top">
        <div className="att-score-big">
          <b className="num">{a.score}</b><span>/100</span>
        </div>
        <div style={{ minWidth: 0, display: "flex", flexDirection: "column", gap: 4 }}>
          <span className="att-score-kind">{secName(a.section)}{a.category ? ` · ${catName(a.category)}` : ""}</span>
          {a.verdict && <b className="att-score-verdict">{verdictText(a.verdict)}</b>}
          <span className="att-score-pts num">{t("attPoints", { p: a.points, m: a.max_points, c: a.correct, t: a.total })}</span>
        </div>
      </div>
      {a.record && <span className="att-record">🏅 {t("attRecord")}</span>}
      <ScoreScale score={a.score} category={a.category} />
      {nt && <span className="att-next">{nt}</span>}
      {a.sections && (
        <div className="att-parts">
          {parts.map((k) => {
            const v = a.sections?.[k];
            if (!v) return null;
            return (
              <div key={k} className={`att-part ${k}`}>
                <div className="row"><span>{secName(k)}</span><b className="num">{v[0]}/{v[1]}</b></div>
                <span className="bar"><i style={{ width: `${v[1] ? (v[0] / v[1]) * 100 : 0}%` }} /></span>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
