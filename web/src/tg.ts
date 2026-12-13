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
  initDataUnsafe?: { user?: { id: number; first_name?: string; language_code?: string }; start_param?: string };
  ready(): void;
  expand(): void;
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
};

export const tg: WebApp | undefined = (window as unknown as { Telegram?: { WebApp?: WebApp } }).Telegram?.WebApp;

export function initTelegram(): void {
  try {
    tg?.ready();
    tg?.expand();
    tg?.setHeaderColor?.("#111113");
    tg?.setBackgroundColor?.("#111113");
    tg?.setBottomBarColor?.("#111113");
  } catch {
    /* older clients */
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
