import { useEffect, useState } from "react";
import { api, appToken, ApiError, type LibraryTest, type Me } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { haptic } from "../tg";
import { Icon, Spinner, toast } from "../ui";
import { startDuel } from "../duel";

const BOT_USERNAME = "SimpleQuizzer_bot";   // the battle page's invite links point here

/** "Guruh testi": pick a quiz, a battle room opens on this server, the battle page loads.
 *  duel (#/duel): the same list, but the invite is shared first (duel.ts). */
export default function BattlePick({ me, duel = false }: { me: Me; duel?: boolean }) {
  const [tests, setTests] = useState<LibraryTest[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [opening, setOpening] = useState<string | null>(null);

  useEffect(() => {
    api.library()
      .then((l) => setTests(l.tests.filter((x) => x.total > 0)))
      .catch((e: ApiError) => setErr(e.status === 0 ? t("offline") : t("loadError")));
  }, []);

  const open = async (quizId: string) => {
    if (opening) return;
    if (duel) {
      setOpening(quizId);
      if (!(await startDuel(quizId, me))) setOpening(null);
      return;
    }
    haptic.select();
    setOpening(quizId);
    try {
      const { room_id } = await api.battle(quizId);
      const q = new URLSearchParams({ room: room_id, bot: BOT_USERNAME, from: "app" });
      if (appToken) {                        // no initData: the battle page signs in with the token
        q.set("t", appToken);
        q.set("name", me.first_name || "");
      }
      location.href = `/?${q}`;
    } catch (e) {
      setOpening(null);
      toast((e as ApiError).status === 0 ? t("offline") : t("loadError"), "bad");
    }
  };

  return (
    <div className="page stagger">
      <section className={`hero-tile ${duel ? "coral" : "slate"} wide`} style={{ cursor: "default", minHeight: 120 }}>
        <span style={{ display: "flex", flexDirection: "column", gap: 6, maxWidth: "66%" }}>
          <span className="t">{t(duel ? "duelTitle" : "groupTest")}</span>
          <span className="s">{t(duel ? "duelHint" : "battleHint")}</span>
        </span>
        <span className="art" aria-hidden="true">{duel ? "🥊" : "⚔️"}</span>
      </section>
      {err && <div className="card pad dim">{err}</div>}
      {!tests && !err && <div className="empty"><Spinner /></div>}
      {tests && !tests.length && (
        <div className="empty">
          <p>{t("battleEmpty")}</p>
          <button className="btn btn-primary" onClick={() => go({ name: "create" }, true)}>{t("emptyAction")}</button>
        </div>
      )}
      {tests && tests.length > 0 && (
        <section style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {tests.map((x) => (
            <button key={x.quiz_id} className="row-link" disabled={!!opening} onClick={() => open(x.quiz_id)}>
              <span className={`badge ${duel ? "coral" : "slate"}`}>{duel ? <span aria-hidden="true">⚔️</span> : <Icon name="users" />}</span>
              <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
                <span className="ellipsis" style={{ fontWeight: 900 }}>{x.title}</span>
                <span className="label">{t("questionsN", { n: x.total })}</span>
              </span>
              {opening === x.quiz_id ? <Spinner /> : <span className="muted"><Icon name="chevron" /></span>}
            </button>
          ))}
        </section>
      )}
      {opening && <p className="label" style={{ textAlign: "center" }}>{t("creatingRoom")}</p>}
    </div>
  );
}
