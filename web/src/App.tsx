import { useEffect, useState } from "react";
import { api, ApiError, type Me } from "./api";
import { setLang, t, money, type Lang } from "./i18n";
import { go, useRoute, type Route } from "./router";
import { tg, setBackButton } from "./tg";
import { Icon, ToastHost, Spinner } from "./ui";
import Library from "./screens/Library";
import Create from "./screens/Create";
import Player from "./screens/Player";
import Result from "./screens/Result";
import Editor from "./screens/Editor";
import NewQuiz from "./screens/NewQuiz";
import SplitQuiz from "./screens/SplitQuiz";
import BattlePick from "./screens/BattlePick";
import Avtotest from "./screens/Avtotest";

/** q_<quiz id>, mistakes or create: from a t.me/<bot>/<app>?startapp=… link, or from
 *  /app/?s=… on the bot's web_app buttons (Telegram puts its own launch data in the hash,
 *  so the hash can't carry the route there). */
function routeFromStartParam(): Route | null {
  const p = tg?.initDataUnsafe?.start_param || new URLSearchParams(location.search).get("s") || "";
  if (p.startsWith("q_")) return { name: "quiz", id: p.slice(2) };
  if (p === "mistakes") return { name: "mistakes" };
  if (p === "create") return { name: "create" };
  if (p === "new_file") return { name: "new", kind: "file" };
  if (p === "new_topic") return { name: "new", kind: "topic" };
  if (p === "avt_uz" || p === "avt_ru") return { name: "avtotest", lang: p === "avt_ru" ? "ru" : "uz" };
  return null;
}

export default function App() {
  const route = useRoute();
  const [me, setMe] = useState<Me | null>(null);
  const [fatal, setFatal] = useState<string | null>(null);

  useEffect(() => {
    const code = tg?.initDataUnsafe?.user?.language_code || navigator.language || "uz";
    setLang((code.startsWith("ru") ? "ru" : code.startsWith("en") ? "en" : "uz") as Lang);
    const start = routeFromStartParam();
    if (start && !location.hash.startsWith("#/")) go(start, true);
    api.me()
      .then((m) => {
        setLang(m.language);
        setMe(m);
      })
      .catch((e: ApiError) => setFatal(e.status === 401 ? t("openFromBot") : e.status === 0 ? t("offline") : t("loadError")));
  }, []);

  // Telegram's back button on every screen but the two tabs.
  useEffect(() => {
    const top = route.name === "library" || route.name === "create";
    return setBackButton(top ? null : () => (history.length > 1 ? history.back() : go({ name: "library" }, true)));
  }, [route]);

  if (fatal) {
    return (
      <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}>
        <Icon name="alert" size={24} />
        <p className="h2">{fatal}</p>
        <button className="btn btn-secondary" onClick={() => location.reload()}>{t("retry")}</button>
      </div>
    );
  }
  if (!me) {
    return <div className="empty" style={{ minHeight: "80vh", justifyContent: "center" }}><Spinner /></div>;
  }

  if (route.name === "quiz") return <><Player key={route.id} quizId={route.id} /><ToastHost /></>;
  if (route.name === "mistakes") return <><Player key={"m" + (route.quizId || "")} review quizId={route.quizId} /><ToastHost /></>;
  if (route.name === "result") return <><Result /><ToastHost /></>;
  if (route.name === "editor") return <><Editor /><ToastHost /></>;
  if (route.name === "new" && route.kind === "file") return <><SplitQuiz /><ToastHost /></>;
  if (route.name === "new") return <><NewQuiz key={route.kind} kind={route.kind} /><ToastHost /></>;
  if (route.name === "battle") return <><BattlePick me={me} /><ToastHost /></>;
  if (route.name === "avtotest") return <><Avtotest key={route.lang} lang={route.lang} /><ToastHost /></>;

  const tab = route.name;
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">SimpleQuiz</div>
        <nav aria-label="Asosiy">
          <button aria-current={tab === "library" ? "page" : undefined} onClick={() => go({ name: "library" })}><Icon name="book" />{t("library")}</button>
          <button aria-current={tab === "create" ? "page" : undefined} onClick={() => go({ name: "create" })}><Icon name="plusSquare" />{t("create")}</button>
          <button onClick={() => go({ name: "mistakes" })}><Icon name="rotate" />{t("mistakes")}</button>
        </nav>
        <div className="who">
          <span aria-hidden="true" style={{ width: 32, height: 32, borderRadius: "50%", background: "var(--surf3)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 13, color: "var(--text2)" }}>
            {(me.first_name || "?")[0].toUpperCase()}
          </span>
          <span style={{ display: "flex", flexDirection: "column", minWidth: 0 }}>
            <span className="ellipsis" style={{ fontSize: 14 }}>{me.first_name}</span>
            <span className="num muted" style={{ fontSize: 12 }}>{money(me.balance_uzs)} {t("sum")}</span>
          </span>
        </div>
      </aside>
      <div className="main">{tab === "library" ? <Library me={me} /> : <Create />}</div>
      <nav className="tabbar" aria-label="Asosiy">
        <button aria-current={tab === "library" ? "page" : undefined} onClick={() => go({ name: "library" })}><Icon name="book" />{t("library")}</button>
        <button aria-current={tab === "create" ? "page" : undefined} onClick={() => go({ name: "create" })}><Icon name="plusSquare" />{t("create")}</button>
      </nav>
      <ToastHost />
    </div>
  );
}
