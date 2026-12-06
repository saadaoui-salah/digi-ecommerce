"use client";

import { useEffect } from "react";
import { CheckCircle2 } from "lucide-react";

import { useI18n } from "@/lib/i18n";

/**
 * Centered order confirmation for immediate orders: title, content, button.
 * Closes via the button, clicking outside, or Escape. Never auto-dismisses.
 */
export function OrderPurchasedDialog({
  open,
  onClose,
  title,
  content,
  credentials,
  buttonLabel,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  content: string;
  credentials?: string;
  buttonLabel: string;
}) {
  const { t } = useI18n();

  useEffect(() => {
    if (!open) return;
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="order-purchased-title"
        className="w-full max-w-md rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-2xl"
      >
        <div className="flex items-center gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-300">
            <CheckCircle2 className="size-5" />
          </span>
          <h2 id="order-purchased-title" className="text-lg font-semibold">
            {title}
          </h2>
        </div>

        <p className="mt-3 text-sm leading-6 text-muted-foreground">{content}</p>

        {credentials && (
          <pre className="mt-3 max-h-48 overflow-auto rounded-lg border border-border bg-muted/50 p-3 text-xs leading-5 whitespace-pre-wrap break-all">
            {credentials}
          </pre>
        )}

        <div className="mt-5 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="btn-animate rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
          >
            {buttonLabel || t("notifications.ok")}
          </button>
        </div>
      </div>
    </div>
  );
}
