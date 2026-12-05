/**
 * System-level (desktop) alerts for new orders.
 *
 * What is achievable with this stack, and what is not:
 *
 * * **Possible today, no extra infrastructure** — the page polls the unread feed,
 *   and the moment an alert arrives it asks a *service worker* to raise a native
 *   Notification. That keeps working while the tab sits in another window or is
 *   minimised, because the notification belongs to the worker rather than to the
 *   document (Chrome deprecates the bare `new Notification()` path for exactly this
 *   reason). Requires the staff member to grant notification permission once.
 * * **Not possible without new infrastructure** — waking a *closed* tab. That needs
 *   the Push API: a VAPID key pair, a stored per-browser `PushSubscription`, and
 *   Celery sending to the browser's push endpoint (`pywebpush`). Django + Vite can
 *   do it, but it is a second delivery system with its own keys and failure modes,
 *   so the durable e-mail outbox already covers the "nobody has the site open"
 *   case. `subscribeToPush()` below is the seam for it.
 *
 * Everything here is best-effort and silent on failure: a browser that blocks
 * notifications must never break the dashboard.
 */

const WORKER_URL = "/sw-notifications.js";

let registrationPromise: Promise<ServiceWorkerRegistration | null> | null = null;

export function notificationsSupported(): boolean {
  return typeof window !== "undefined" && "Notification" in window;
}

export function currentPermission(): NotificationPermission | "unsupported" {
  if (!notificationsSupported()) return "unsupported";
  return Notification.permission;
}

/** `https` or `localhost` — a service worker cannot register on a LAN IP over http. */
export function canRegisterWorker(): boolean {
  return (
    typeof navigator !== "undefined" &&
    "serviceWorker" in navigator &&
    (window.isSecureContext || window.location.protocol === "https:")
  );
}

/** Registers once and reuses the promise, so a poll loop cannot spawn workers. */
export function ensureNotificationWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!canRegisterWorker()) return Promise.resolve(null);
  if (!registrationPromise) {
    registrationPromise = navigator.serviceWorker
      .register(WORKER_URL, { scope: "/" })
      .then(async (registration) => {
        // `showNotification` needs an *active* worker. `ready` resolves when there is
        // one, but a browser that defers activation must not hang the caller.
        try {
          await Promise.race([
            navigator.serviceWorker.ready,
            new Promise((resolve) => window.setTimeout(resolve, 3000)),
          ]);
        } catch {
          // Still return the registration: the fallback path may work.
        }
        return registration;
      })
      .catch(() => null);
  }
  return registrationPromise;
}

/** Ask the browser for permission. A rejection is remembered by the browser itself. */
export async function requestNotificationPermission(): Promise<NotificationPermission> {
  if (!notificationsSupported()) return "denied";
  try {
    return await Notification.requestPermission();
  } catch {
    return Notification.permission;
  }
}

export interface DesktopAlertOptions {
  body?: string;
  /** Dedupes repeat alerts for the same order across tabs. */
  tag?: string;
  /** Router-relative path the click should land on. */
  path?: string;
  icon?: string;
}

/**
 * Raise a native notification. Prefers the service worker (works with a hidden
 * tab), falls back to the page constructor, and gives up quietly if both fail.
 */
export async function showDesktopAlert(
  title: string,
  options: DesktopAlertOptions = {},
): Promise<boolean> {
  if (!notificationsSupported() || Notification.permission !== "granted") return false;
  const settings: NotificationOptions = {
    body: options.body,
    tag: options.tag,
    icon: options.icon ?? "/apple-touch-icon.png",
    data: { path: options.path },
  };
  const registration = await ensureNotificationWorker();
  if (registration) {
    try {
      await registration.showNotification(title, settings);
      return true;
    } catch {
      // Older Safari/Firefox builds reject worker notifications: try the page path.
    }
  }
  try {
    new Notification(title, settings);
    return true;
  } catch {
    return false;
  }
}

/**
 * Seam for real Web Push (closed tabs). Needs VAPID keys exposed through the API,
 * a subscription endpoint, and a server-side push sender — see DOCKER.md notes.
 */
export async function subscribeToPush(_publicVapidKey: string): Promise<PushSubscription | null> {
  if (!canRegisterWorker() || !("PushManager" in window)) return null;
  const registration = await ensureNotificationWorker();
  if (!registration) return null;
  try {
    return await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: _publicVapidKey,
    });
  } catch {
    return null;
  }
}
