import type { TopicPlace } from "./api";
import { t } from "./i18n";

/** The topic's name; questions written above the first topic line have none. */
export const topicName = (name?: string | null) => name || t("topicOther");

/** "Yurak", or "Yurak · 2-qism" when the topic has several parts. */
export const placeLabel = (p: Partial<TopicPlace>) =>
  (p.tparts ?? 1) > 1 ? `${topicName(p.topic)} · ${t("partN", { n: p.tn ?? 1 })}` : topicName(p.topic);

/** Label of the i-th part in a finished split. */
export function partTitle(parts: { topic?: string | null }[], i: number): string {
  if (!parts.some((p) => p.topic)) return t("partN", { n: i + 1 });
  let from = i, to = i;
  while (from > 0 && parts[from - 1].topic === parts[i].topic) from--;
  while (to < parts.length - 1 && parts[to + 1].topic === parts[i].topic) to++;
  return placeLabel({ topic: parts[i].topic || "", tn: i - from + 1, tparts: to - from + 1 });
}
