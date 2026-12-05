import { useCallback, useEffect, useRef, useState } from "react";
import { Bell, CheckCheck, ClipboardList, Inbox, MonitorSmartphone } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  currentPermission,
  ensureNotificationWorker,
  requestNotificationPermission,
  showDesktopAlert,
} from "@/lib/browser-notifications";
import {
  FEED_LIMIT,
  NOTIFICATION_POLL_MS,
  fetchNotificationFeed,
  formatAlertAge,
  markAllNotificationsRead,
  markNotificationsRead,
  sortByNewest,
} from "@/lib/notifications";
import type { StaffNotification } from "@/lib/notifications";
import { cn } from "@/lib/utils";

/** Where an alert takes a staff member: the order under review. */
function alertPath(row: StaffNotification): string {
  const orderId = row.payload.order_id ?? row.order;
  return row.payload.href || (orderId ? `/admin/orders/${orderId}` : "/admin");
}

/**
 * Staff-only order alerts: a badge for what is waiting, a toast for what just
 * landed, and (once permitted) a native notification for a hidden tab.
 *
 * The list is polled rather than pushed. WebSockets/SSE would need a
 * channel layer, an ASGI server and a pub/sub broker on top of the current WSGI +
 * Celery deployment, and the durable e-mail outbox already covers the case where
 * nobody has the site open. Twenty seconds is invisible for a queue that humans
 * work in minutes, and the same poll also refreshes the badge.
 */
export default function NotificationBell() {
  const navigate = useNavigate();
  const [unread, setUnread] = useState(0);
  const [feed, setFeed] = useState<StaffNotification[]>([]);
  const [desktop, setDesktop] = useState<NotificationPermission | "unsupported">(
    currentPermission(),
  );
  const [open, setOpen] = useState(false);
  /** Ids already announced this session: one toast per order, never a storm. */
  const announced = useRef<Set<number>>(new Set());
  /** Orders that were already waiting at first sight are a badge, not news. */
  const primed = useRef(false);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const announce = useCallback(
    (row: StaffNotification) => {
      const path = alertPath(row);
      toast(row.title, {
        description: row.body,
        duration: 12_000,
        action: { label: "Review", onClick: () => navigate(path) },
      });
      // Only when the person already granted permission from the panel below.
      if (currentPermission() === "granted") {
        void showDesktopAlert(row.title, {
          body: row.body,
          path,
          tag: `printservice-order-${row.payload.order_id ?? row.id}`,
        });
      }
    },
    [navigate],
  );

  const poll = useCallback(async () => {
    try {
      // Unread only: once a row is acknowledged it leaves the feed for good, so a
      // reload or a second tab can never re-announce an order already handled.
      const {
        results,
        unread_count,
      } = await fetchNotificationFeed({ unreadOnly: true, limit: FEED_LIMIT });
      if (!mounted.current) return;
      setUnread(unread_count);
      setFeed(sortByNewest(results));

      const fresh = results.filter((row) => !announced.current.has(row.id));
      results.forEach((row) => announced.current.add(row.id));
      // The first paint is history, not news: an unread badge, no toast pile-up.
      if (!primed.current) {
        primed.current = true;
        return;
      }
      // Newest five, announced oldest first so the freshest order ends on top.
      sortByNewest(fresh)
        .slice(0, 5)
        .reverse()
        .forEach(announce);
    } catch {
      // A dead API must not spam toasts or break the shell; the badge just stalls.
    }
  }, [announce]);

  useEffect(() => {
    // Mounted only for staff (AppShell decides), so this can poll unconditionally.
    void poll();
    const timer = window.setInterval(() => void poll(), NOTIFICATION_POLL_MS);
    const onVisible = () => {
      if (!document.hidden) void poll();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [poll]);

  const dismiss = useCallback(
    async (ids: number[]) => {
      ids.forEach((id) => announced.current.add(id));
      try {
        await markNotificationsRead(ids);
        await poll();
      } catch {
        // The next poll reconciles it.
      }
    },
    [poll],
  );

  const clearAll = useCallback(async () => {
    try {
      await markAllNotificationsRead();
      // Empty the panel outright: that is what the unread-only poll will report a
      // moment later, so the view never flickers between cleared and stale.
      setUnread(0);
      setFeed([]);
    } catch {
      // Ignored for the same reason as a failed poll.
    }
  }, []);

  const enableDesktop = useCallback(async () => {
    // Registering the worker on the click keeps it inside a user gesture, which is
    // what Safari requires, and avoids a permission prompt on every page load.
    await ensureNotificationWorker();
    const permission = await requestNotificationPermission();
    setDesktop(permission);
    if (permission === "granted") {
      toast.success("Desktop alerts are on.", {
        description: "New orders will appear even when this tab is in the background.",
      });
    } else if (permission === "denied") {
      toast.error("Your browser is blocking notifications for this site.");
    }
  }, []);

  const openRow = useCallback(
    (row: StaffNotification) => {
      void dismiss([row.id]);
      navigate(alertPath(row));
    },
    [dismiss, navigate],
  );

  const badge = unread > 99 ? "99+" : String(unread);

  return (
    <DropdownMenu open={open} onOpenChange={(next) => setOpen(next)}>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className={cn(
            "relative h-10 w-10 text-white/90 hover:bg-white/10 hover:text-white focus-visible:ring-2 focus-visible:ring-white/70",
            open && "bg-white/10 text-white",
          )}
          aria-label={
            unread > 0 ? `Order alerts, ${unread} unread` : "Order alerts, none unread"
          }
        >
          <Bell className="h-5 w-5" aria-hidden="true" />
          {unread > 0 && (
            <span
              className="absolute -right-0.5 -top-0.5 min-w-5 rounded-full bg-gold px-1 text-[11px] font-bold leading-5 text-gold-foreground"
              aria-hidden="true"
            >
              {badge}
            </span>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80">
        <DropdownMenuLabel className="flex items-center justify-between gap-2 font-semibold">
          <span>Order alerts</span>
          {unread > 0 && (
            <button
              type="button"
              onClick={() => void clearAll()}
              className="text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <CheckCheck className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
              Mark all read
            </button>
          )}
        </DropdownMenuLabel>
        <DropdownMenuSeparator />

        {feed.length === 0 ? (
          <div className="flex items-center gap-2 px-2 py-6 text-sm text-muted-foreground">
            <Inbox className="h-4 w-4" aria-hidden="true" />
            Nothing waiting. New orders will show up here on their own.
          </div>
        ) : (
          feed.map((row) => (
            <DropdownMenuItem
              key={row.id}
              onSelect={() => openRow(row)}
              className="min-h-0 cursor-pointer items-start gap-2 py-2"
            >
              <ClipboardList
                className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground"
                aria-hidden="true"
              />
              <span className="flex min-w-0 flex-col">
                <span className="truncate text-sm font-semibold">{row.title}</span>
                <span className="truncate text-xs text-muted-foreground">{row.body}</span>
                <span className="text-[11px] text-muted-foreground">
                  {formatAlertAge(row.created_at)}
                </span>
              </span>
            </DropdownMenuItem>
          ))
        )}

        <DropdownMenuSeparator />
        <div className="px-2 py-1.5">
          {desktop === "granted" ? (
            <p className="flex items-center gap-2 text-xs text-muted-foreground">
              <MonitorSmartphone className="h-3.5 w-3.5" aria-hidden="true" />
              Desktop alerts are on for this browser.
            </p>
          ) : desktop === "denied" ? (
            <p className="text-xs text-muted-foreground">
              Desktop alerts are blocked in your browser settings — in-app toasts
              still work.
            </p>
          ) : (
            <>
              <p className="mb-1.5 text-xs text-muted-foreground">
                Get a system alert for new orders, even when this tab is in the
                background.
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="w-full"
                onClick={() => void enableDesktop()}
              >
                <Bell className="mr-2 h-4 w-4" aria-hidden="true" />
                Enable desktop alerts
              </Button>
            </>
          )}
        </div>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
