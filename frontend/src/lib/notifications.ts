import { api } from "@/lib/api";

/**
 * Staff alert feed behind the header bell.
 *
 * The server owns the read/unread state, which is what lets a toast fire exactly
 * once per order: the bell polls only *unread* rows, acknowledges them, and only
 * then announces them. A second tab that gets there first simply receives an empty
 * poll.
 */
export interface StaffNotification {
  id: number;
  kind: "new_order";
  title: string;
  body: string;
  payload: {
    order_id?: number;
    tracking_id?: string;
    amount?: string;
    href?: string;
  };
  order: number | null;
  created_at: string;
  read_at: string | null;
}

export interface NotificationFeed {
  results: StaffNotification[];
  unread_count: number;
}

/**
 * 20s is the compromise between "real time" and not hammering the API: a queued
 * order is usually minutes from being reviewed, and the browser throttles this to
 * about a minute anyway while the tab is hidden (the desktop notification still
 * fires from the service worker there).
 */
export const NOTIFICATION_POLL_MS = 20_000;

export const FEED_LIMIT = 20;

export async function fetchNotificationFeed({
  unreadOnly = false,
  limit = FEED_LIMIT,
}: {
  unreadOnly?: boolean;
  limit?: number;
} = {}): Promise<NotificationFeed> {
  const { data } = await api.get<NotificationFeed>("/notifications/", {
    params: { unread_only: unreadOnly ? "1" : "0", limit },
  });
  return { results: data?.results ?? [], unread_count: data?.unread_count ?? 0 };
}

/** Acknowledge alerts so they are announced once. Returns how many actually moved. */
export async function markNotificationsRead(ids: number[]): Promise<number> {
  if (ids.length === 0) return 0;
  const { data } = await api.post<{ updated: number }>("/notifications/read/", { ids });
  return data?.updated ?? 0;
}

export async function markAllNotificationsRead(): Promise<number> {
  const { data } = await api.post<{ updated: number }>("/notifications/read/", { all: true });
  return data?.updated ?? 0;
}

/** Newest-first is what the API returns; guard anyway so the panel stays sane. */
export function sortByNewest(rows: StaffNotification[]): StaffNotification[] {
  return [...rows].sort((a, b) => b.created_at.localeCompare(a.created_at));
}

/** "just now / 4m ago / 2h ago / Mar 12" — enough context for a queue alert. */
export function formatAlertAge(iso: string, now: number = Date.now()): string {
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const seconds = Math.max(0, Math.round((now - then) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return new Date(then).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
