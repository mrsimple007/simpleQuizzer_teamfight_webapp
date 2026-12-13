import type { CSSProperties } from "react";
import { t, money } from "../i18n";
import { go } from "../router";
import { openTelegram, tg } from "../tg";
import { Icon } from "../ui";

const QUIZ_BOT = "https://t.me/Simplequizzer_bot";
const SLIDES_BOT = "https://t.me/Simplepresentation_maker_bot";
const PRICE_FROM = 3000;   // get_quiz_price in the bot: 3 000 so'm for 1–20 questions

/** Hand off to the bot chat with ?start=mk_<kind>: Telegram sends "/start mk_<kind>" and the
 *  bot answers with the next step (what to send, or which quiz to share). Since Bot API 7.0
 *  openTelegramLink keeps the app open, so close it too. */
function toBotChat(kind: "file" | "topic" | "group") {
  openTelegram(`${QUIZ_BOT}?start=mk_${kind}`);
  if (tg?.initData) setTimeout(() => tg?.close(), 300);
}

export default function Create() {
  return (
    <div className="page" style={{ gap: 12 }}>
      <header style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
        <h1 className="h1">{t("create")}</h1>
        <span className="label">{t("priceFrom", { p: money(PRICE_FROM) })}</span>
      </header>

      <section className="card pad" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <h2 style={{ fontSize: 18, fontWeight: 500 }}>{t("fromFile")}</h2>
          <p className="dim" style={{ fontSize: 14 }}>{t("fromFileText")}</p>
        </div>
        <button className="btn btn-primary btn-lg btn-block" onClick={() => toBotChat("file")}><Icon name="upload" />{t("sendFile")}</button>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 12 }}>
        <Tile icon="chat" title={t("byTopic")} text={t("byTopicText")} onClick={() => toBotChat("topic")} />
        <Tile icon="pen" title={t("manual")} text={t("manualText")} onClick={() => go({ name: "editor" })} />
      </div>

      <button className="row-link" style={{ padding: 16, borderRadius: 16 }} onClick={() => toBotChat("group")}>
        <span className="dim"><Icon name="users" size={20} /></span>
        <span style={{ flex: 1, display: "flex", flexDirection: "column", gap: 2 }}>
          <span style={{ fontWeight: 500 }}>{t("groupTest")}</span>
          <span className="label">{t("groupTestText")}</span>
        </span>
        <span className="muted"><Icon name="chevron" /></span>
      </button>

      <section className="card" aria-label="SimpleSlides" style={{ marginTop: 12, overflow: "hidden" }}>
        <SlideStack />
        <div style={{ padding: 16, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
            <h2 className="h2" style={{ fontSize: 16 }}>{t("slidesTitle")}</h2>
            <p className="dim" style={{ fontSize: 14 }}>{t("slidesText")}</p>
          </div>
          <button className="btn btn-secondary btn-block" onClick={() => openTelegram(SLIDES_BOT)}>{t("slidesOpen")}<Icon name="external" size={16} /></button>
        </div>
      </section>
    </div>
  );
}

function Tile({ icon, title, text, onClick }: { icon: "chat" | "pen"; title: string; text: string; onClick: () => void }) {
  return (
    <button className="card" onClick={onClick}
      style={{ textAlign: "left", padding: 16, display: "flex", flexDirection: "column", gap: 12, transition: "background-color 120ms var(--ease)" }}
      onMouseEnter={(e) => (e.currentTarget.style.background = "var(--surf2)")}
      onMouseLeave={(e) => (e.currentTarget.style.background = "")}>
      <span className="dim"><Icon name={icon} size={20} /></span>
      <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        <span style={{ fontWeight: 500 }}>{title}</span>
        <span className="label">{text}</span>
      </span>
    </button>
  );
}

/** A small stack of slides drawn in code: the one picture on this screen. */
function SlideStack() {
  const paper = (bg: string, rot: number, left: number, top: number, w = 168, h = 96): CSSProperties => ({
    position: "absolute", left: `calc(50% - 110px + ${left}px)`, top, width: w, height: h, borderRadius: 6,
    background: bg, transform: `rotate(${rot}deg)`, boxShadow: "0 8px 20px rgba(0,0,0,0.35)",
  });
  return (
    <div aria-hidden="true" style={{ height: 132, position: "relative", background: "var(--surf2)", borderBottom: "1px solid var(--line)", overflow: "hidden" }}>
      <div style={paper("#e9e6df", 6, 68, 30)} />
      <div style={paper("#f3f1ec", -3, 32, 24)} />
      <div style={{ ...paper("#fbfaf7", 0, 0, 20, 184, 104), padding: "12px 14px", display: "flex", flexDirection: "column", gap: 6 }}>
        <span style={{ fontSize: 10, fontWeight: 600, color: "#1d2b4f", lineHeight: 1.2 }}>Fotosintez bosqichlari</span>
        <div style={{ display: "flex", gap: 10, flex: 1 }}>
          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 4, paddingTop: 2 }}>
            {[100, 80, 90, 60].map((w, i) => <span key={i} style={{ height: 3, width: w + "%", borderRadius: 2, background: "#c9cdd6" }} />)}
          </div>
          <div style={{ width: 62, display: "flex", alignItems: "flex-end", gap: 4, paddingBottom: 2 }}>
            {[[22, "#9fb4d9"], [36, "#6d8cc4"], [48, "#2f5aa8"]].map(([h, c], i) => <span key={i} style={{ flex: 1, height: h as number, borderRadius: 2, background: c as string }} />)}
          </div>
        </div>
      </div>
    </div>
  );
}
