import { useEffect, useState } from "react";
import { api, ApiError, type Me } from "./api";
import { setLang, t, money, type Lang, type TKey } from "./i18n";
import { go, useRoute, type Route } from "./router";
import { tg, setBackButton } from "./tg";
import { initial } from "./game";
import { Icon, ToastHost, Spinner, type IconName } from "./ui";
import Library from "./screens/Library";
import Create from "./screens/Create";
import Player from "./screens/Player";
import Result from "./screens/Result";
import CollectionScreen from "./screens/Collection";
import Editor from "./screens/Editor";
import NewQuiz from "./screens/NewQuiz";
import SplitQuiz from "./screens/SplitQuiz";
import BattlePick from "./screens/BattlePick";
import Avtotest from "./screens/Avtotest";
import Premium from "./screens/Premium";
import Profile from "./screens/Profile";
import Flashcards from "./screens/Flashcards";
import { OtmUni, UniPrompt } from "./screens/Otm";
import Rating from "./screens/Rating";
import Daily from "./screens/Daily";
import UniDuel from "./screens/UniDuel";
import Wrapped from "./screens/Wrapped";
import Attestation from "./screens/Attestation";

/** q_<quiz id>, mistakes or create: from a t.me/<bot>/<app>?startapp=… link, or from
 *  /app/?s=… on the bot's web_app buttons (Telegram puts its own launch data in the hash,
 *  so the hash can't carry the route there). */
function routeFromStartParam(): Route | null {
  const p = tg?.initDataUnsafe?.start_param || new URLSearchParams(location.search).get("s") || "";
  if (p.startsWith("q_")) return { name: "quiz", id: p.slice(2) };
  if (/^c_[0-9a-fA-F-]{36}$/.test(p)) return { name: "col", id: p.slice(2) };   // the bot's collection "📱 Ilovada ochish"
  if (p === "mistakes") return { name: "mistakes" };
  if (p === "create") return { name: "create" };
  if (p === "new_file") return { name: "new", kind: "file" };
  if (p === "new_topic") return { name: "new", kind: "topic" };
  if (p === "premium") return { name: "premium" };
  if (p === "profile") return { name: "profile" };
  if (p === "cards") return { name: "cards" };
  if (p === "daily") return { name: "daily" };
  if (p === "otm") return { name: "rating", tab: "otm" };
  if (p === "otmpick") return { name: "rating", tab: "otm", pick: true };      // the bot's "Universitetni tanlash"
  if (/^otmjoin_\d{1,5}$/.test(p)) return { name: "rating", tab: "otm", join: Number(p.slice(8)) };
  if (/^otmreq_\d{1,5}$/.test(p)) return { name: "rating", tab: "otm", join: Number(p.slice(7)), req: true };   // an admin added my university
  if (p === "rating") return { name: "rating" };
  if (p === "duel") return { name: "battle", duel: true };
  if (p === "uniduel") return { name: "uniduel" };
  if (p === "att") return { name: "att" };                                      // 🎓 the bot's attestation "📱 Ilovada ochish"
  if (p === "wrapped" || p === "wrapped_demo") return { name: "wrapped", demo: p === "wrapped_demo" };   // 🎆 the bot's 2026 teaser
  if (/^ud_\d{1,15}$/.test(p)) return { name: "uniduel", id: Number(p.slice(3)) };       // the bot's "⚔️ Duelni boshlash"
  if (p === "avt_uz" || p === "avt_ru") return { name: "avtotest", lang: p === "avt_ru" ? "ru" : "uz" };
  return null;
}

const TABS: { name: "library" | "create" | "rating" | "premium" | "profile"; icon: IconName; label: TKey }[] = [
  { name: "library", icon: "book", label: "library" },
  { name: "create", icon: "plusSquare", label: "create" },
  { name: "rating", icon: "trophy", label: "rating" },
  { name: "premium", icon: "gem", label: "premium" },
  { name: "profile", icon: "user", label: "profile" },
];

export default function App() {
  const route = useRoute();
  const [me, setMe] = useState<Me | null>(null);
  const [fatal, setFatal] = useState<string | null>(null);

  useEffect(() => {
    const code = tg?.initDataUnsafe?.user?.language_code || navigator.language || "uz";
    setLang((code.startsWith("ru") ? "ru" : code.startsWith("en") ? "en" : "uz") as Lang);
    const start = routeFromStartParam();
    const plain = !start && !location.hash.startsWith("#/");     // opened with no screen asked for
    if (start && !location.hash.startsWith("#/")) go(start, true);
    if (start?.name === "daily") api.seen("s_daily").catch(() => {});      // once per user per day on the server
    api.me()
      .then((m) => {
        setLang(m.language);
        // 🧭 first visit: Kunlik 10, not the library (51% of new users answered nothing on day one;
        // 5% of them came back next day, 45% of those who started Kunlik 10). Back goes to the library.
        if (plain && m.first_visit) { go({ name: "daily" }, true); api.seen("first_visit").catch(() => {}); }
        setMe(m);
      })
      .catch((e: ApiError) => setFatal(e.status === 401 ? t("openFromBot") : e.status === 0 ? t("offline") : t("loadError")));
  }, []);

  // Telegram's back button on every screen but the tabs.
  useEffect(() => {
    const top = TABS.some((x) => x.name === route.name);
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
    return (
      <div className="boot" aria-busy="true">
        <img className="boot-logo" src={`${import.meta.env.BASE_URL}brand/badge.png`} alt="SimpleQuizzer" />
        <b className="boot-name">SimpleQuizzer</b>
        <Spinner />
      </div>
    );
  }

  if (route.name === "quiz") return <><Player key={route.id} quizId={route.id} /><ToastHost /></>;
  if (route.name === "mistakes") return <><Player key={"m" + (route.quizId || "")} review quizId={route.quizId} /><ToastHost /></>;
  if (route.name === "col") return <><CollectionScreen key={route.id} id={route.id} /><ToastHost /></>;
  if (route.name === "result") return <><Result me={me} /><ToastHost /></>;
  if (route.name === "editor") return <><Editor /><ToastHost /></>;
  if (route.name === "new" && route.kind === "file") return <><SplitQuiz /><ToastHost /></>;
  if (route.name === "new") return <><NewQuiz key={route.kind} kind={route.kind} /><ToastHost /></>;
  if (route.name === "battle") return <><BattlePick key={route.duel ? "d" : "b"} me={me} duel={!!route.duel} /><ToastHost /></>;
  if (route.name === "avtotest") return <><Avtotest key={route.lang} lang={route.lang} /><ToastHost /></>;
  if (route.name === "otmUni") return <><OtmUni key={route.id} id={route.id} /><ToastHost /></>;
  if (route.name === "att") return <><Attestation key={`${route.s || ""}/${route.c || ""}`} s={route.s} c={route.c} /><ToastHost /></>;
  if (route.name === "daily") return <><Daily /><ToastHost /></>;
  if (route.name === "wrapped") return <><Wrapped key={route.demo ? "d" : "w"} me={me} demo={!!route.demo} /><ToastHost /></>;
  if (route.name === "uniduel") return <><UniDuel key={route.id || 0} id={route.id} /><ToastHost /></>;
  if (route.name === "cards") return <><Flashcards key={route.quizId || ""} quizId={route.quizId} /><ToastHost /></>;

  const tab = route.name;
  const nav = TABS.map((x) => (
    <button key={x.name} className={x.name === "premium" ? "gold" : undefined} aria-current={tab === x.name ? "page" : undefined}
      onClick={() => go({ name: x.name })}><Icon name={x.icon} /><span>{t(x.label)}</span></button>
  ));
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">SimpleQuiz</div>
        <nav aria-label="Asosiy">
          {nav}
          <button onClick={() => go({ name: "cards" })}><Icon name="cards" /><span>{t("cards")}</span></button>
          <button onClick={() => go({ name: "mistakes" })}><Icon name="rotate" /><span>{t("mistakes")}</span></button>
        </nav>
        <div className="who">
          <span className="avatar" aria-hidden="true" style={{ width: 34, height: 34, fontSize: 15 }}>
            {initial(me.first_name)}
          </span>
          <span style={{ display: "flex", flexDirection: "column", minWidth: 0 }}>
            <span className="ellipsis" style={{ fontSize: 14 }}>{me.first_name}</span>
            <span className="num muted" style={{ fontSize: 12 }}>{money(me.balance_uzs)} {t("sum")}</span>
          </span>
        </div>
      </aside>
      <div className="main">
        {tab === "library" ? <Library me={me} />
          : tab === "rating" ? <Rating key={route.tab || ""} me={me} tab={route.tab} join={route.join} req={route.req} openPicker={route.pick} />
          : tab === "premium" ? <Premium />
          : tab === "profile" ? <Profile me={me} />
          : <Create />}
      </div>
      <nav className="tabbar" aria-label="Asosiy">
        {nav}
      </nav>
      <UniPrompt off={route.name === "rating" && (!!route.join || !!route.pick)} />
      <ToastHost />
    </div>
  );
}
