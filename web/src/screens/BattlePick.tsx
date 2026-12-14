import { useEffect, useState } from "react";
import { api, appToken, ApiError, type LibraryTest, type Me } from "../api";
import { t } from "../i18n";
import { go } from "../router";
import { haptic } from "../tg";
import { Icon, Spinner, toast } from "../ui";

const BOT_USERNAME = "SimpleQuizzer_bot";   // the battle page's invite links point here

/** "Guruh testi": pick a quiz, a battle room opens on this server, the battle page loads. */
export default function BattlePick({ me }: { me: Me }) {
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
    <div className="screen">
      <header style={{ display: "flex", alignItems: "center", gap: 8, padding: "12px 20px 8px 12px" }}>
        <button className="icon-btn" aria-label={t("create")} onClick={() => (history.length > 1 ? history.back() : go({ name: "create" }, true))}><Icon name="back" /></button>
        <h1 style={{ flex: 1, fontSize: 17, fontWeight: 500 }}>{t("groupTest")}</h1>
      </header>
      <main className="screen-body">
        <p className="dim" style={{ fontSize: 14 }}>{t("battleHint")}</p>
        {err && <div className="card pad dim">{err}</div>}
        {!tests && !err && <div className="empty"><Spinner /></div>}
        {tests && !tests.length && (
          <div className="empty">
            <p>{t("battleEmpty")}</p>
            <button className="btn btn-secondary" onClick={() => go({ name: "create" }, true)}>{t("emptyAction")}</button>
          </div>
        )}
        {tests && tests.map((x) => (
          <button key={x.quiz_id} className="row-link" disabled={!!opening} onClick={() => open(x.quiz_id)}>
            <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
              <span className="ellipsis" style={{ fontWeight: 500 }}>{x.title}</span>
              <span className="label">{t("questionsN", { n: x.total })}</span>
            </span>
            {opening === x.quiz_id ? <Spinner /> : <span className="muted"><Icon name="users" /></span>}
          </button>
        ))}
        {opening && <p className="label" style={{ textAlign: "center" }}>{t("creatingRoom")}</p>}
      </main>
    </div>
  );
}
