// 🏛 Phase 2: the weekly university (OTM) rating. A university's score is the ball of its
// 50 best students this week; ball comes from "Kunlik 10", Avtotest, the exam and fixed
// mistakes, at most 300 a day (the server counts all of it). A university can be changed
// once in 30 days. Styles: .otm-* in styles.css.
import { useEffect, useMemo, useState } from "react";
import { api, ApiError, type Me, type Otm as Data, type OtmPage, type OtmRow, type University } from "../api";
import { t, shortDate, money, type TKey } from "../i18n";
import { go } from "../router";
import { confirmDialog, haptic } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { BallMeter, GameAvatar, PlayerSheet, patchGame, reloadGame } from "../game";

const KINDS = ["Davlat", "Xususiy", "Filial", "Boshqa"] as const;
const CHANGE_DAYS = 30;
const TONES = ["blue", "green", "coral", "purple", "honey", "slate"];

/** The same university always gets the same tile colour. */
function tone(id: number): string {
  return TONES[id % TONES.length];
}

export function UniMark({ u, size = 44 }: { u: { id: number; short: string; name: string }; size?: number }) {
  const label = (u.short || u.name).replace(/^(.{0,7}).*$/, "$1");
  return (
    <span className={`uni-mark ${tone(u.id)}`} style={{ width: size, height: size, fontSize: Math.min(size * 0.3, (size * 1.2) / Math.max(label.length, 3)) }}
      aria-hidden="true">{label}</span>
  );
}

function nextChange(setAt: string | null): Date | null {
  if (!setAt) return null;
  const d = new Date(setAt);
  if (isNaN(+d)) return null;
  d.setDate(d.getDate() + CHANGE_DAYS);
  return d > new Date() ? d : null;
}

function weekRange(start: string): string {
  const a = new Date(start + "T00:00:00");
  const b = new Date(a);
  b.setDate(a.getDate() + 6);
  return `${shortDate(a.toISOString())} – ${shortDate(b.toISOString())}`;
}

export default function Otm({ me }: { me: Me }) {
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [picking, setPicking] = useState(false);

  const load = () => {
    setErr(null);
    api.otm().then(setData).catch((e: ApiError) =>
      setErr(e.status === 404 ? t("gOtmOff") : e.status === 0 ? t("offline") : t("loadError")));
  };
  useEffect(load, []);

  const lock = nextChange(data?.mine?.set_at ?? null);
  const top = data?.board.slice(0, 3) || [];
  const rest = data?.board.slice(3) || [];
  const mineOnBoard = data?.mine && data.board.some((b) => b.id === data.mine!.id);

  return (
    <div className="page otm stagger">
      <header className="otm-hero">
        <span className="otm-pillar" aria-hidden="true">🏛</span>
        <h1>{t("gOtmTitle")}</h1>
        <p>{t("gOtmSub")}</p>
        {data && <span className="otm-week num">{weekRange(data.week_start)}</span>}
      </header>

      {err && (
        <div className="card pad" style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ flex: 1 }} className="dim">{err}</span>
          <button className="btn btn-secondary" onClick={load}>{t("retry")}</button>
        </div>
      )}
      {!data && !err && <div className="empty"><Spinner /></div>}

      {data && (
        <>
          {data.mine ? (
            <section className="otm-mine">
              <button className="otm-mine-main" onClick={() => go({ name: "otmUni", id: data.mine!.id })}>
                <UniMark u={data.mine} size={54} />
                <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                  <span className="label">{t("gOtmMine")}</span>
                  <span className="nm ellipsis">{data.mine.short || data.mine.name}</span>
                  <span className="dim ellipsis" style={{ fontSize: 13 }}>{data.mine.name}</span>
                </span>
                <span className="otm-rank num">{data.mine.rank ? `#${data.mine.rank}` : "—"}</span>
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
            <button className="otm-pick-cta press" onClick={() => setPicking(true)}>
              <span className="e" aria-hidden="true">🎓</span>
              <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
                <b>{t("gOtmPick")}</b>
                <span>{t("gOtmPickSub")}</span>
              </span>
              <Icon name="chevron" />
            </button>
          )}

          <BallMeter today={data.ball_today} cap={data.ball_cap} />

          <button className="otm-daily press" onClick={() => go({ name: "daily" })}>
            <span className="e" aria-hidden="true">🗓️</span>
            <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2, textAlign: "left" }}>
              <b>{t("gDaily")}</b>
              <span>{t("gDailySub")}</span>
            </span>
            <span className="go"><Icon name="play" /></span>
          </button>

          <div className="otm-ways" aria-label={t("gOtmWays")}>
            {([["🗓️", "gWayDaily"], ["🚗", "gWayAvt"], ["📝", "gWayExam"], ["🩹", "gWayFix"]] as [string, TKey][]).map(([e, k]) => (
              <span key={k}><i aria-hidden="true">{e}</i>{t(k)}</span>
            ))}
          </div>

          {data.board.length === 0 ? (
            <p className="empty">{t("gOtmEmpty")}</p>
          ) : (
            <>
              <section className="otm-podium" aria-label={t("gOtmTop3")}>
                {[top[1], top[0], top[2]].map((u, i) => u && <Step key={u.id} u={u} place={[2, 1, 3][i]} mine={u.id === data.mine?.id} />)}
              </section>
              {rest.length > 0 && (
                <div className="lb">
                  {rest.map((u) => <UniRow key={u.id} u={u} mine={u.id === data.mine?.id} />)}
                </div>
              )}
              {data.mine && !mineOnBoard && (
                <p className="label" style={{ textAlign: "center" }}>{t("gOtmNotYet")}</p>
              )}
              {data.total > data.board.length && (
                <p className="label" style={{ textAlign: "center" }}>{t("gOtmMore", { n: data.total - data.board.length })}</p>
              )}
            </>
          )}
          <p className="note">{t("gOtmRules")}</p>
        </>
      )}

      {picking && (
        <UniPicker current={data?.mine?.id ?? null} firstName={me.first_name}
          onClose={() => setPicking(false)}
          onSaved={(id) => { setPicking(false); patchGame({ university_id: id }); load(); reloadGame(); }} />
      )}
    </div>
  );
}

function Step({ u, place, mine }: { u: OtmRow; place: number; mine: boolean }) {
  return (
    <button className={`otm-step p${place} ${mine ? "me" : ""}`} onClick={() => go({ name: "otmUni", id: u.id })}>
      <span className="medal" aria-hidden="true">{["🥇", "🥈", "🥉"][place - 1]}</span>
      <UniMark u={u} size={place === 1 ? 58 : 48} />
      <span className="nm ellipsis">{u.short || u.name}</span>
      <span className="block">
        <b className="num">{money(u.score)}</b>
        <span>{t("gBall")}</span>
      </span>
    </button>
  );
}

function UniRow({ u, mine }: { u: OtmRow; mine: boolean }) {
  return (
    <button className={`lb-row tap ${mine ? "me" : ""}`} onClick={() => go({ name: "otmUni", id: u.id })}>
      <span className="r num">{u.rank}</span>
      <UniMark u={u} size={36} />
      <span className="who" style={{ display: "flex", flexDirection: "column", minWidth: 0 }}>
        <span className="ellipsis">{u.short || u.name}</span>
        <span className="label ellipsis" style={{ fontWeight: 700 }}>{u.region} · {t("gOtmStudentsN", { n: u.members })}</span>
      </span>
      <span className="sc num" style={{ color: "var(--accent)" }}>{money(u.score)}</span>
    </button>
  );
}

// ── picker: search, grouped by kind ──

function UniPicker({ current, onClose, onSaved }: {
  current: number | null; firstName: string; onClose: () => void; onSaved: (id: number) => void;
}) {
  const [items, setItems] = useState<University[] | null>(null);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.universities().then((r) => setItems(r.items)).catch(() => { toast(t("loadError"), "bad"); onClose(); });
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const needle = q.trim().toLocaleLowerCase();
  const groups = useMemo(() => {
    const hit = (items || []).filter((u) => !needle ||
      `${u.name} ${u.short} ${u.region}`.toLocaleLowerCase().includes(needle));
    return KINDS.map((k) => [k, hit.filter((u) => (KINDS as readonly string[]).includes(u.kind) ? u.kind === k : k === "Boshqa")] as const)
      .filter(([, list]) => list.length);
  }, [items, needle]);

  const choose = async (u: University) => {
    if (u.id === current) return onClose();
    if (!(await confirmDialog(t("gOtmConfirm", { name: u.short || u.name, n: CHANGE_DAYS })))) return;
    setBusy(true);
    try {
      await api.setUniversity(u.id);
      haptic.ok();
      toast(t("gOtmSaved", { name: u.short || u.name }), "ok");
      onSaved(u.id);
    } catch (e) {
      const s = (e as ApiError).status;
      toast(s === 409 ? t("gOtmTooSoon") : s === 0 ? t("offline") : t("loadError"), "bad");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sheet-wrap" role="dialog" aria-modal="true" aria-label={t("gOtmPick")} onClick={onClose}>
      <div className="sheet otm-picker" onClick={(e) => e.stopPropagation()}>
        <span className="grab" aria-hidden="true" />
        <h2>{t("gOtmPick")}</h2>
        <label className="lib-search">
          <span className="muted"><Icon name="search" size={18} /></span>
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("gOtmSearch")} aria-label={t("gOtmSearch")} autoFocus />
          {q && <button type="button" className="clear" aria-label={t("close")} onClick={() => setQ("")}><Icon name="x" size={14} /></button>}
        </label>
        <div className="otm-picker-list">
          {!items && <div className="empty"><Spinner /></div>}
          {items && groups.length === 0 && <p className="empty">{t("emptySearch")}</p>}
          {groups.map(([kind, list]) => (
            <section key={kind}>
              <h3 className="label">{t(("uniKind_" + kind) as TKey)} · {list.length}</h3>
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
        </div>
        <p className="note">{t("gOtmPickNote", { n: CHANGE_DAYS })}</p>
      </div>
    </div>
  );
}

// ── one university: place and top students ──

export function OtmUni({ id }: { id: number }) {
  const [data, setData] = useState<OtmPage | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [card, setCard] = useState<{ pos: number; name: string } | null>(null);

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
            <UniMark u={data} size={72} />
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
            {data.students.length === 0 && <p className="empty">{t("gOtmNoStudents")}</p>}
            <div className="lb">
              {data.students.map((s) => {
                const inner = (
                  <>
                    <span className={`r num ${s.rank <= 3 ? "medal" : ""}`}>{s.rank <= 3 ? ["🥇", "🥈", "🥉"][s.rank - 1] : s.rank}</span>
                    <GameAvatar letter={(s.first_name || "?")[0].toUpperCase()} level={s.level} frame={s.frame} size={34} ring={false} />
                    <span className="who ellipsis">{s.first_name}{s.is_me ? ` (${t("lbYou")})` : ""}</span>
                    <span className="sc num" style={{ color: "var(--accent)" }}>{t("ballN", { n: s.ball })}</span>
                    {s.can_open && <span className="muted" aria-hidden="true"><Icon name="chevron" /></span>}
                  </>
                );
                return s.can_open ? (
                  <button key={s.pos} className={`lb-row tap ${s.is_me ? "me" : ""}`} onClick={() => setCard({ pos: s.pos, name: s.first_name })}>{inner}</button>
                ) : (
                  <div key={s.pos} className={`lb-row ${s.is_me ? "me" : ""}`}>{inner}</div>
                );
              })}
            </div>
          </section>
        </>
      )}
      {card && (
        <PlayerSheet pos={card.pos} name={card.name} ball onClose={() => setCard(null)} onStale={load}
          load={() => api.otmPlayer(id, card.pos, card.name)} />
      )}
    </div>
  );
}
