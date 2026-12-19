import { t } from "./i18n";
import { go } from "./router";

/** ⚔️ "Challenge a friend" card: opens the duel picker (#/duel). In Reyting and Profile. */
export function DuelCard() {
  return (
    <button className="duel-cta press" onClick={() => go({ name: "battle", duel: true })}>
      <span className="e" aria-hidden="true">⚔️</span>
      <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 1, textAlign: "left" }}>
        <b>{t("duelCta")}</b>
        <span>{t("duelCardSub")}</span>
      </span>
      <span className="go" aria-hidden="true">🥊</span>
    </button>
  );
}
