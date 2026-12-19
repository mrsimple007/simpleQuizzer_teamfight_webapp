// ⚔️ Duel: one quiz, two players, a live room on this server. Used from the result screen,
// the Library rows, Reyting, Profile and the duel picker (#/duel).
// Flow (owner's choice, 2026-12-19): open the room, show Telegram's share sheet with the
// invite first, then take the sender into the room. The invite is a bot deep link
// (join_battle_<room>_<quiz>), so a new user lands in the bot and gets signed up; if the room has
// expired by then, the bot offers the same quiz solo and a "challenge back" button.
import { api, appToken, ApiError, type Me } from "./api";
import { t } from "./i18n";
import { BOT_USERNAME, haptic, openTelegram } from "./tg";
import { toast } from "./ui";

export type DuelScore = { title: string; correct: number; total: number };

/** The invite: with a score it dares the friend to beat it. */
export function duelText(score?: DuelScore): string {
  if (score && score.total > 0) {
    return t("duelInviteScore", { title: score.title.slice(0, 80), a: score.correct, b: score.total });
  }
  return t("duelInvite");
}

export function joinLink(roomId: string, quizId: string): string {
  return `https://t.me/${BOT_USERNAME}?start=join_battle_${roomId}_${quizId}`;
}

let busy = false;

/** Opens a room, the share sheet, then the room. Returns false when it could not start. */
export async function startDuel(quizId: string, me: Me, score?: DuelScore): Promise<boolean> {
  if (busy) return false;
  busy = true;
  haptic.select();
  try {
    const { room_id } = await api.battle(quizId, "duel");      // 1v1: no team picking
    const link = joinLink(room_id, quizId);
    openTelegram(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(duelText(score))}`);
    const q = new URLSearchParams({ room: room_id, bot: BOT_USERNAME, from: "app" });
    if (appToken) {                        // no initData: the battle page signs in with the token
      q.set("t", appToken);
      q.set("name", me.first_name || "");
    }
    // Let the share sheet open first; the room page then waits for the friend.
    window.setTimeout(() => { location.href = `/?${q}`; }, 600);
    return true;
  } catch (e) {
    const s = (e as ApiError).status;
    toast(s === 0 ? t("offline") : s === 503 ? t("duelBusy") : t("loadError"), "bad");
    return false;
  } finally {
    window.setTimeout(() => { busy = false; }, 1500);
  }
}
