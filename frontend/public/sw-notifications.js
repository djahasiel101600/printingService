/*
 * Notification worker for the PrintEasy staff dashboard.
 *
 * Its only job is to *own* the system notifications so they still appear when the
 * dashboard tab is hidden or in another window: Chrome expects `showNotification`
 * to come from a ServiceWorkerRegistration rather than the deprecated page-level
 * `new Notification()`. The page raises alerts (it already has the session); this
 * worker makes them stick around and handles the click.
 *
 * No VAPID keys and no push service are involved. A `push` handler is included so
 * that real Web Push (waking closed tabs) only needs a subscription endpoint and a
 * server-side sender later — nothing here changes.
 */

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

/** Focus a window we already have, or open the order the alert points at. */
self.addEventListener("notificationclick", (event) => {
  const target = (event.notification.data && event.notification.data.path) || "/admin";
  event.notification.close();
  event.waitUntil(
    self.clients
      .matchAll({ type: "window", includeUncontrolled: true })
      .then((clientList) => {
        const fresh = new URL(target, self.location.origin).href;
        for (const client of clientList) {
          if ("focus" in client) {
            if (client.url !== fresh && "navigate" in client) return client.navigate(fresh);
            return client.focus();
          }
        }
        return self.clients.openWindow(fresh);
      }),
  );
});

/** Unused until a push subscription exists; keeps the worker ready for one. */
self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = { title: "PrintEasy", body: "" };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "PrintEasy", {
      body: data.body || "",
      tag: data.tag,
      icon: "/apple-touch-icon.png",
      data: { path: data.path },
    }),
  );
});
