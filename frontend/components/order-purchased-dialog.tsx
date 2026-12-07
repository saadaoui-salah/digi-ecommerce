"use client";

import { useEffect } from "react";
import { CheckCircle2 } from "lucide-react";

import { CopyButton } from "@/components/copy-button";
import { formatTableDate } from "@/lib/datetime";
import { useI18n } from "@/lib/i18n";

/** One delivered credential, split out of the `email|password` line. */
type DeliveredCode = {
  email: string;
  password: string;
};

function parseCode(line: string): DeliveredCode {
  const [email, ...rest] = line.split("|");
  return {
    email: (email ?? "").trim(),
    password: rest.join("|").trim(),
  };
}

/**
 * Centered order confirmation for immediate orders: title, content, every
 * delivered code with its own copy button, and the button.
 * Closes via the button, clicking outside, or Escape. Never auto-dismisses.
 */
export function OrderPurchasedDialog({
  open,
  onClose,
  title,
  content,
  codes = [],
  createdAt,
  buttonLabel,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  content: string;
  /** One `email|password` line per code bought — a quantity of 3 is three. */
  codes?: string[];
  /** When the order was placed, shown with its time. */
  createdAt?: string;
  buttonLabel: string;
}) {
  const { t, locale } = useI18n();

  useEffect(() => {
    if (!open) return;
    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  if (!open) return null;

  const delivered = codes.map(parseCode).filter((code) => code.email || code.password);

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
        className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-2xl"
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

        {createdAt && (
          <p className="mt-1 text-xs text-muted-foreground">
            {t("orders.colDate")}: {formatTableDate(createdAt, locale)}
          </p>
        )}

        {delivered.length > 0 && (
          <div className="mt-4 space-y-2">
            {delivered.map((code, index) => (
              <div
                key={`${code.email}-${index}`}
                className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3"
              >
                <p className="text-[11px] font-medium tracking-[0.18em] text-emerald-700 uppercase dark:text-emerald-300">
                  {delivered.length > 1
                    ? `${t("product.yourCode")} ${index + 1}`
                    : t("product.yourCode")}
                </p>
                <dl className="mt-2 space-y-1.5">
                  <div className="flex items-center justify-between gap-3">
                    <dt className="text-xs text-muted-foreground">
                      {t("product.codeEmail")}
                    </dt>
                    <dd className="flex min-w-0 items-center gap-2">
                      <span className="truncate font-mono text-xs font-medium text-foreground">
                        {code.email}
                      </span>
                      <CopyButton value={code.email} />
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <dt className="text-xs text-muted-foreground">
                      {t("product.codePassword")}
                    </dt>
                    <dd className="flex min-w-0 items-center gap-2">
                      <span className="truncate font-mono text-xs font-medium text-foreground">
                        {code.password}
                      </span>
                      <CopyButton value={code.password} />
                    </dd>
                  </div>
                </dl>
              </div>
            ))}
          </div>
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
