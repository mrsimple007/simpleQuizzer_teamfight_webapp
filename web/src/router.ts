import { useEffect, useState } from "react";

// Hash routes, so the bot can link straight to a screen: /app/#/quiz/<id>
/** 🏆 Reyting tab segments: universities, players this week, my university's students. */
export type RatingTab = "otm" | "players" | "uni";
const RATING_TABS: RatingTab[] = ["otm", "players", "uni"];

export type Route =
  | { name: "library" }
  | { name: "create" }
  | { name: "editor" }
  | { name: "quiz"; id: string }
  | { name: "col"; id: string }            // 📚 a collection's parts
  | { name: "mistakes"; quizId?: string }
  | { name: "result" }
  | { name: "new"; kind: "file" | "topic" }
  | { name: "battle"; duel?: boolean }      // duel: pick a quiz for a 1v1, share first
  | { name: "avtotest"; lang: "uz" | "ru" }
  | { name: "premium" }
  | { name: "profile" }
  | { name: "cards"; quizId?: string }
  | { name: "rating"; tab?: RatingTab; join?: number; req?: boolean; pick?: boolean }   // join: a friend's university (invite), req: the one I asked for, pick: open the picker (bot's "choose your university")
  | { name: "otmUni"; id: number }
  | { name: "daily" }
  | { name: "uniduel"; id?: number }       // ⚔️ university duels: the hub, or one duel
  | { name: "wrapped"; demo?: boolean }    // 🎆 2026 year-in-review story (demo: sample numbers)
  | { name: "att"; s?: string; c?: string };   // 🎓 teacher attestation (s, c: subject + category picked)

export function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  switch (parts[0]) {
    case "create": return { name: "create" };
    case "editor": return { name: "editor" };
    case "quiz": return parts[1] ? { name: "quiz", id: parts[1] } : { name: "library" };
    case "col": return parts[1] ? { name: "col", id: parts[1] } : { name: "library" };
    case "mistakes": return { name: "mistakes", quizId: parts[1] };
    case "result": return { name: "result" };
    case "new": return { name: "new", kind: parts[1] === "topic" ? "topic" : "file" };
    case "battle": return { name: "battle" };
    case "duel": return { name: "battle", duel: true };
    case "avtotest": return { name: "avtotest", lang: parts[1] === "ru" ? "ru" : "uz" };
    case "premium": return { name: "premium" };
    case "profile": return { name: "profile" };
    case "cards": return { name: "cards", quizId: parts[1] };
    case "rating": {
      const tab = RATING_TABS.find((x) => x === parts[1]);
      const m = tab === "otm" ? /^(r?)(\d{1,5})$/.exec(parts[2] ?? "") : null;
      return m ? { name: "rating", tab, join: Number(m[2]), ...(m[1] ? { req: true } : {}) } : { name: "rating", tab };
    }
    // old links: #/otm is the Reyting tab's university board, #/otm/<id> one university
    case "otm": return Number(parts[1]) > 0 ? { name: "otmUni", id: Number(parts[1]) } : { name: "rating", tab: "otm" };
    case "daily": return { name: "daily" };
    case "wrapped": return parts[1] === "demo" ? { name: "wrapped", demo: true } : { name: "wrapped" };
    case "att": return { name: "att", ...(parts[1] ? { s: parts[1] } : {}), ...(parts[1] && parts[2] ? { c: parts[2] } : {}) };
    case "uniduel": return /^\d{1,15}$/.test(parts[1] ?? "") ? { name: "uniduel", id: Number(parts[1]) } : { name: "uniduel" };
    default: return { name: "library" };
  }
}

export function href(r: Route): string {
  switch (r.name) {
    case "quiz": return `#/quiz/${encodeURIComponent(r.id)}`;
    case "col": return `#/col/${encodeURIComponent(r.id)}`;
    case "mistakes": return r.quizId ? `#/mistakes/${encodeURIComponent(r.quizId)}` : "#/mistakes";
    case "new": return `#/new/${r.kind}`;
    case "avtotest": return `#/avtotest/${r.lang}`;
    case "cards": return r.quizId ? `#/cards/${encodeURIComponent(r.quizId)}` : "#/cards";
    case "otmUni": return `#/otm/${r.id}`;
    case "battle": return r.duel ? "#/duel" : "#/battle";
    case "uniduel": return r.id ? `#/uniduel/${r.id}` : "#/uniduel";
    case "wrapped": return r.demo ? "#/wrapped/demo" : "#/wrapped";
    case "att": return r.s ? `#/att/${encodeURIComponent(r.s)}${r.c ? `/${encodeURIComponent(r.c)}` : ""}` : "#/att";
    case "rating": return r.tab ? `#/rating/${r.tab}${r.tab === "otm" && r.join ? `/${r.req ? "r" : ""}${r.join}` : ""}` : "#/rating";
    default: return `#/${r.name}`;
  }
}

export function go(r: Route, replace = false) {
  if (replace) history.replaceState(null, "", href(r));
  else location.hash = href(r);
  if (replace) window.dispatchEvent(new HashChangeEvent("hashchange"));
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parse(location.hash));
  useEffect(() => {
    const on = () => {
      setRoute(parse(location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
