// Thin wrapper over Telegram.WebApp (loaded by telegram-web-app.js in index.html).
// Every call is optional: outside Telegram (local dev) the app still runs.

type Haptic = {
  impactOccurred(style: "light" | "medium" | "heavy" | "rigid" | "soft"): void;
  notificationOccurred(type: "error" | "success" | "warning"): void;
  selectionChanged(): void;
};

type BackButton = { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void };

type WebApp = {
  initData: string;
  initDataUnsafe?: { user?: { id: number; first_name?: string; language_code?: string; photo_url?: string; is_premium?: boolean }; start_param?: string };
  ready(): void;
  expand(): void;
  platform?: string;
  requestFullscreen?(): void;     // Bot API 8.0+
  close(): void;
  setHeaderColor?(c: string): void;
  setBackgroundColor?(c: string): void;
  setBottomBarColor?(c: string): void;
  disableVerticalSwipes?(): void;
  enableVerticalSwipes?(): void;
  enableClosingConfirmation?(): void;
  disableClosingConfirmation?(): void;
  openTelegramLink?(url: string): void;
  openLink?(url: string): void;
  showConfirm?(message: string, cb: (ok: boolean) => void): void;
  HapticFeedback?: Haptic;
  BackButton?: BackButton;
  isVersionAtLeast?(v: string): boolean;
  shareToStory?(mediaUrl: string, params?: { text?: string; widget_link?: { url: string; name?: string } }): void;   // Bot API 7.8+
  switchInlineQuery?(query: string, chatTypes?: ("users" | "bots" | "groups" | "channels")[]): void;
};

export const tg: WebApp | undefined = (window as unknown as { Telegram?: { WebApp?: WebApp } }).Telegram?.WebApp;

export function initTelegram(): void {
  try {
    tg?.ready();
    tg?.expand();
    fullscreenOnPhones();
    tg?.setHeaderColor?.("#161c23");       // = --bg in styles.css
    tg?.setBackgroundColor?.("#161c23");
    tg?.setBottomBarColor?.("#161c23");
  } catch {
    /* older clients */
  }
}

/** Phones open the app full screen (Telegram 8.0+). Telegram's own header goes away; its
 *  close and menu buttons float over the page, so the CSS keeps --safe-t free at the top. */
function fullscreenOnPhones(): void {
  try {
    if (tg?.requestFullscreen && tg.isVersionAtLeast?.("8.0") && ["ios", "android", "android_x"].includes(tg.platform || "")) {
      tg.requestFullscreen();
    }
  } catch {
    /* not allowed here: stays expanded */
  }
}

export const haptic = {
  tap: () => tg?.HapticFeedback?.impactOccurred("light"),
  ok: () => tg?.HapticFeedback?.notificationOccurred("success"),
  bad: () => tg?.HapticFeedback?.notificationOccurred("error"),
  select: () => tg?.HapticFeedback?.selectionChanged(),
};

/** Open a t.me link: inside Telegram it switches chats, elsewhere a new tab. */
export function openTelegram(url: string): void {
  if (tg?.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank", "noopener");
}

export function confirmDialog(message: string): Promise<boolean> {
  return new Promise((resolve) => {
    if (tg?.showConfirm && tg.isVersionAtLeast?.("6.2")) tg.showConfirm(message, resolve);
    else resolve(window.confirm(message));
  });
}

/** Show Telegram's back button while `onBack` is set. */
export function setBackButton(onBack: (() => void) | null): () => void {
  const bb = tg?.BackButton;
  if (!bb || !tg?.isVersionAtLeast?.("6.1")) return () => {};
  if (!onBack) {
    bb.hide();
    return () => {};
  }
  bb.onClick(onBack);
  bb.show();
  return () => {
    bb.offClick(onBack);
    bb.hide();
  };
}

/** While a test is open: no swipe-to-close and ask before closing. */
export function guardPlaying(on: boolean): void {
  try {
    if (on) {
      tg?.disableVerticalSwipes?.();
      tg?.enableClosingConfirmation?.();
    } else {
      tg?.enableVerticalSwipes?.();
      tg?.disableClosingConfirmation?.();
    }
  } catch {
    /* older clients */
  }
}

export const BOT_USERNAME = "Simplequizzer_bot";

/** ⚔️ Kunlik 10 challenge: the chat picker opens and the bot's card (score, "bugun 24:00 gacha",
 *  a ⚔️ Qabul qilish button) goes into the chosen chat. False: older client, use the share link. */
export function shareKunlikCard(right: number, total: number): boolean {
  if (tg?.switchInlineQuery && tg.isVersionAtLeast?.("6.7")) {
    try {
      tg.switchInlineQuery(`kd_${right}_${total}`, ["users", "groups", "channels"]);
      return true;
    } catch {
      /* fall back to the link */
    }
  }
  return false;
}

/** 📤 Share a quiz in one step: Telegram's chat picker opens and the bot's quiz card (the same
 *  as the bot's "Chatni tanlash" button) goes into the chosen chat. Older clients: share link. */
export function shareQuiz(quizId: string, title: string): void {
  if (tg?.switchInlineQuery && tg.isVersionAtLeast?.("6.7")) {
    try {
      tg.switchInlineQuery(`quiz_${quizId}`, ["users", "groups", "channels"]);
      return;
    } catch {
      /* fall back to the link */
    }
  }
  const link = `https://t.me/${BOT_USERNAME}?start=quiz_${quizId}`;
  openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(title)}`);
}

/** 👥 Add the bot to a group and run the quiz there (the bot's "Guruhga ulashish"). */
export function shareToGroup(quizId: string): void {
  openTelegram(`https://t.me/${BOT_USERNAME}?startgroup=groupquiz_${quizId}`);
}

/** My Telegram photo (from the launch data; only https URLs from Telegram), or undefined. */
export function myPhoto(): string | undefined {
  const u = tg?.initDataUnsafe?.user?.photo_url;
  return u && /^https:\/\/[a-z0-9.-]*t\.me\//i.test(u) ? u : undefined;
}

/** Telegram's "post to Story" screen is there (Bot API 7.8+, phones). */
export function canShareStory(): boolean {
  try {
    return !!tg?.shareToStory && !!tg.isVersionAtLeast?.("7.8");
  } catch {
    return false;
  }
}

/** Opens "post to Story" with a picture URL; the link sticker is for Premium users only. */
export function shareStory(url: string, text: string, link: string): void {
  const premium = !!tg?.initDataUnsafe?.user?.is_premium;
  tg?.shareToStory?.(url, { text: text.slice(0, premium ? 2048 : 200),
    ...(premium ? { widget_link: { url: link, name: "SimpleQuizzer" } } : {}) });
}
