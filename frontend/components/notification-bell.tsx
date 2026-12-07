"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Bell, CheckCheck } from "lucide-react";

import { useNotificationPopup } from "@/components/notification-popup";
import { useToast } from "@/components/toast";
import { useSession } from "@/components/use-session";
import { api, type Notification, type Paginated } from "@/lib/api";
import { formatTableDate } from "@/lib/datetime";
import { useI18n, type Locale } from "@/lib/i18n";

const POLL_MS = 20000;

type Translate = (
  key: string,
  vars?: Record<string, string | number>,
) => string;

const statusLabels: Record<string, string> = {
  Pending: "orders.statusPending",
  "In progress": "orders.statusInProgress",
  "Has problems": "orders.statusHasProblems",
  Delivered: "orders.statusDelivered",
  Refunded: "orders.statusRefunded",
  Cancelled: "orders.statusCancelled",
};

/** Approval and order updates get the animated popup; everything else keeps
 *  the small toast. */
const POPUP_KINDS = new Set([
  "account_approved",
  "credit_topup",
  "order_placed",
  "order_assigned",
  "status_changed",
  "order_delivered",
]);

const statusTitles: Record<string, string> = {
  "Your order is waiting for an admin": "notify.statusPending",
  "Your order is in progress": "notify.statusProgress",
  "Your order has a problem": "notify.statusProblem",
  "Your order was delivered": "notify.statusDelivered",
  "Your order was refunded": "notify.statusRefunded",
  "Your order was cancelled": "notify.statusCancelled",
};

/** Staff-written notifications carry all three languages; automatic ones are
 *  English and get translated from their title below. */
function localizedText(item: Notification, locale: Locale) {
  const staffWritten =
    item.kind === "broadcast" ||
    Boolean(
      item.title_fr || item.title_ar || item.body_fr || item.body_ar,
    );
  if (!staffWritten) return { title: item.title, body: item.body || "" };

  const pair =
    locale === "fr"
      ? { title: item.title_fr, body: item.body_fr }
      : locale === "ar"
        ? { title: item.title_ar, body: item.body_ar }
        : { title: "", body: "" };
  return {
    title: pair.title?.trim() ? pair.title : item.title,
    body: pair.body?.trim() ? pair.body : item.body || "",
  };
}

/** Auto notifications are written in English; show them in the UI language. */
function notificationText(item: Notification, tr: Translate, locale: Locale) {
  const { title, body } = localizedText(item, locale);
  let match: RegExpMatchArray | null;

  if (item.kind === "broadcast" || item.title_fr || item.title_ar) {
    return { title, body };
  }

  if (item.kind === "credit_topup") {
    match = body.match(/^([\d.,]+)\s*DA was added.*new balance is ([\d.,]+)\s*DA/);
    return {
      title: tr("notify.creditTitle"),
      body: tr("notify.creditBody", {
        amount: match?.[1] ?? "",
        balance: match?.[2] ?? "",
      }),
    };
  }
  if (title === "We received your order") {
    const product = body.replace(
      /^An admin will start working on (.*) shortly\.$/,
      "$1",
    );
    return {
      title: tr("notify.receivedTitle"),
      body: tr("notify.receivedBody", { product }),
    };
  }
  if (title.startsWith("New on-demand order #")) {
    match = body.match(/^(.*) ordered (.*) \((.*)\)\.$/);
    return {
      title: tr("notify.newOrderTitle", {
        id: title.split("#")[1] ?? "",
      }),
      body: tr("notify.newOrderBody", {
        user: match?.[1] ?? "",
        product: match?.[2] ?? "",
        package: match?.[3] ?? "",
      }),
    };
  }
  if (title === "Your order is ready") {
    const product = body.split(" — ")[0];
    const code = body.split("your code: ")[1] ?? "";
    return {
      title: tr("notify.readyTitle"),
      body: tr("notify.readyBody", { product, code }),
    };
  }
  if (title === "An admin is working on your order") {
    match = body.match(/^(.*) took over order #(\d+)\.$/);
    return {
      title: tr("notify.assignedTitle"),
      body: tr("notify.assignedBody", {
        admin: match?.[1] ?? "",
        id: match?.[2] ?? "",
      }),
    };
  }
  if (title === "Your account has been approved") {
    return {
      title: tr("notify.approvedTitle"),
      body: tr("notify.approvedBody"),
    };
  }
  if (statusTitles[title]) {
    match = body.match(/^Order #(\d+) moved from (.*) to (.*)\.$/);
    const label = (value: string) =>
      statusLabels[value] ? tr(statusLabels[value]) : value;
    return {
      title: tr(statusTitles[title]),
      body: tr("notify.statusBody", {
        id: match?.[1] ?? "",
        previous: label(match?.[2] ?? ""),
        current: label(match?.[3] ?? ""),
      }),
    };
  }
  return { title, body };
}

/**
 * Notification dropdown driven entirely by CSS: the hidden `.notification-peer`
 * checkbox is toggled by its <label>, and the sibling selectors in
 * globals.css open and close the panel with a fade. JavaScript only performs
 * the real action — marking the notifications as read — and unchecks the box
 * when the click lands outside of the panel or on Escape.
 */
export function NotificationBell() {
  const { t, locale } = useI18n();
  const tr = t as Translate;
  const { user } = useSession();
  const { notify } = useToast();
  const { showPopup } = useNotificationPopup();
  const [items, setItems] = useState<Notification[]>([]);
  const [unread, setUnread] = useState(0);
  const seen = useRef<Set<number>>(new Set());
  const firstLoad = useRef(true);
  const root = useRef<HTMLDivElement>(null);
  const id = useId();

  const load = useCallback(async () => {
    try {
      const res = await api<Paginated<Notification>>("/auth/notifications/");
      const results = res.results ?? [];

      if (!firstLoad.current) {
        const fresh = results.filter((item) => !seen.current.has(item.id));
        // The API returns newest first; replay a burst oldest-first so the
        // popups tell the story in order instead of backwards.
        let toastShown = false;
        for (const item of fresh.slice().reverse()) {
          const text = notificationText(item, tr, locale);
          if (POPUP_KINDS.has(item.kind)) {
            showPopup({
              title: text.title,
              body: text.body,
              tone:
                item.kind === "account_approved"
                  ? "approved"
                  : item.kind === "credit_topup"
                    ? "credit"
                    : "order",
            });
          } else if (!toastShown) {
            notify(text.title, "info");
            toastShown = true;
          }
        }
      }
      firstLoad.current = false;

      results.forEach((item) => seen.current.add(item.id));
      setItems(results);
      setUnread(results.filter((item) => !item.is_read).length);
    } catch {
      // Notifications are optional — keep the page working without them.
    }
  }, [locale, notify, showPopup, tr]);

  useEffect(() => {
    if (!user) return;
    // Deferred so the first load happens outside of the effect body.
    const kickoff = setTimeout(load, 0);
    const timer = setInterval(load, POLL_MS);
    return () => {
      clearTimeout(kickoff);
      clearInterval(timer);
    };
  }, [user, load]);

  // The checkbox is the open state, so JavaScript only has to uncheck it.
  useEffect(() => {
    function handleClick(event: MouseEvent) {
      const box = document.getElementById(id) as HTMLInputElement | null;
      if (!box?.checked) return;
      if (root.current?.contains(event.target as Node)) return;
      box.checked = false;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      const box = document.getElementById(id) as HTMLInputElement | null;
      if (box?.checked) box.checked = false;
    }

    document.addEventListener("click", handleClick);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("click", handleClick);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [id]);

  const markAllRead = useCallback(async () => {
    setUnread(0);
    setItems((current) => current.map((item) => ({ ...item, is_read: true })));
    try {
      await api("/auth/notifications/", { method: "POST", body: JSON.stringify({}) });
    } catch {
      // Keep the optimistic state even if the request fails.
    }
  }, []);

  if (!user) return null;

  return (
    <div className="relative" ref={root}>
      {/* Hidden toggle: the panel and its animation are pure CSS. */}
      <input
        id={id}
        type="checkbox"
        className="notification-peer sr-only"
        aria-label={t("notifications.title")}
        onChange={(event) => {
          // Opening the panel is the moment the notifications are read.
          if (event.target.checked && unread > 0) markAllRead();
        }}
      />

      <label
        htmlFor={id}
        title={t("notifications.title")}
        className="btn-animate relative grid size-9 cursor-pointer place-items-center rounded-lg border border-border bg-card/60 text-muted-foreground outline-none hover:border-foreground/20 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40"
      >
        <Bell className="size-4" />
        {unread > 0 && (
          <span className="absolute -top-1 -end-1 grid min-w-4 place-items-center rounded-full bg-primary px-1 text-[10px] font-semibold leading-4 text-primary-foreground">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
        <span className="sr-only">{t("notifications.title")}</span>
      </label>

      <div className="notification-menu absolute end-0 top-full z-50 mt-2 w-80 overflow-hidden rounded-xl border border-border bg-popover text-popover-foreground shadow-2xl shadow-foreground/10">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <p className="text-sm font-medium">{t("notifications.title")}</p>
          <button
            type="button"
            onClick={markAllRead}
            className="flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
          >
            <CheckCheck className="size-3.5" />
            {t("notifications.markAllRead")}
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto">
          {items.length === 0 ? (
            <p className="px-4 py-8 text-center text-sm text-muted-foreground">
              {t("notifications.empty")}
            </p>
          ) : (
            items.map((item) => {
              const text = notificationText(item, tr, locale);
              return (
              <div
                key={item.id}
                className={`border-b border-border/60 px-4 py-3 last:border-0 ${
                  item.is_read ? "" : "bg-sky-500/5"
                }`}
              >
                <p className="text-sm font-medium text-foreground">
                  {text.title}
                </p>
                {text.body && (
                  <p className="mt-0.5 text-xs leading-5 text-muted-foreground">
                    {text.body}
                  </p>
                )}
                <p className="mt-1 text-[11px] text-muted-foreground/80">
                  {formatTableDate(item.created_at, locale)}
                </p>
              </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
