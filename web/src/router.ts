import { useEffect, useState } from "react";

// Hash routes, so the bot can link straight to a screen: /app/#/quiz/<id>
export type Route =
  | { name: "library" }
  | { name: "create" }
  | { name: "editor" }
  | { name: "quiz"; id: string }
  | { name: "mistakes"; quizId?: string }
  | { name: "result" }
  | { name: "new"; kind: "file" | "topic" }
  | { name: "battle" }
  | { name: "avtotest"; lang: "uz" | "ru" }
  | { name: "premium" }
  | { name: "profile" }
  | { name: "cards"; quizId?: string }
  | { name: "otm" }
  | { name: "otmUni"; id: number }
  | { name: "daily" };

export function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  switch (parts[0]) {
    case "create": return { name: "create" };
    case "editor": return { name: "editor" };
    case "quiz": return parts[1] ? { name: "quiz", id: parts[1] } : { name: "library" };
    case "mistakes": return { name: "mistakes", quizId: parts[1] };
    case "result": return { name: "result" };
    case "new": return { name: "new", kind: parts[1] === "topic" ? "topic" : "file" };
    case "battle": return { name: "battle" };
    case "avtotest": return { name: "avtotest", lang: parts[1] === "ru" ? "ru" : "uz" };
    case "premium": return { name: "premium" };
    case "profile": return { name: "profile" };
    case "cards": return { name: "cards", quizId: parts[1] };
    case "otm": return Number(parts[1]) > 0 ? { name: "otmUni", id: Number(parts[1]) } : { name: "otm" };
    case "daily": return { name: "daily" };
    default: return { name: "library" };
  }
}

export function href(r: Route): string {
  switch (r.name) {
    case "quiz": return `#/quiz/${encodeURIComponent(r.id)}`;
    case "mistakes": return r.quizId ? `#/mistakes/${encodeURIComponent(r.quizId)}` : "#/mistakes";
    case "new": return `#/new/${r.kind}`;
    case "avtotest": return `#/avtotest/${r.lang}`;
    case "cards": return r.quizId ? `#/cards/${encodeURIComponent(r.quizId)}` : "#/cards";
    case "otmUni": return `#/otm/${r.id}`;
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
