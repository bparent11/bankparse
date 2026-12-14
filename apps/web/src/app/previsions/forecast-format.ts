import { useSyncExternalStore } from "react";

import type { ForecastItem, Frequency } from "@/lib/api";
import { formatDate } from "@/lib/format";

export const FREQUENCY_LABELS: Record<Frequency, string> = {
  once: "Une seule fois",
  weekly: "Chaque semaine",
  monthly: "Chaque mois",
  quarterly: "Chaque trimestre",
  yearly: "Chaque année",
};

export const FREQUENCY_SHORT: Record<Frequency, string> = {
  once: "une fois",
  weekly: "par semaine",
  monthly: "par mois",
  quarterly: "par trimestre",
  yearly: "par an",
};

const pad = (n: number) => String(n).padStart(2, "0");

/** Local calendar date as ISO "YYYY-MM-DD" (not UTC: late in the evening would otherwise be tomorrow). */
export const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

/** ISO date + n months (end of month kept: 31 jan + 1 month = 28 or 29 feb). */
export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const target = new Date(y, m - 1 + months, 1);
  const lastDay = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
  return isoDay(new Date(target.getFullYear(), target.getMonth(), Math.min(d, lastDay)));
}

const subscribe = () => () => {};
/**
 * Today's date, read in the browser only: null while the page is prerendered and hydrated, so the static shell
 * never contains a date.
 */
export function useToday(): string | null {
  return useSyncExternalStore(
    subscribe,
    () => isoDay(new Date()),
    () => null,
  );
}

/** "Chaque mois · du 12 janv. 2025 au 12 déc. 2025 (12 fois)", "Le 1 mars 2025", "Chaque mois · dès le …, sans fin". */
export function describeSchedule(item: ForecastItem): string {
  if (item.frequency === "once") return `Le ${formatDate(item.start_date)}`;
  const every = FREQUENCY_LABELS[item.frequency];
  if (item.last_date == null) return `${every} · dès le ${formatDate(item.start_date)}, sans fin`;
  const count = item.occurrences ? ` (${item.occurrences} fois)` : "";
  return `${every} · du ${formatDate(item.start_date)} au ${formatDate(item.last_date)}${count}`;
}

/** French decimal input ("1 234,50") to a number, or NaN. */
export const parseAmount = (text: string) => Number(text.replace(/\s/g, "").replace(",", "."));
