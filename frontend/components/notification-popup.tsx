"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  type ReactNode,
} from "react";
import { CheckCircle2, Package, Wallet, X } from "lucide-react";

import { useI18n } from "@/lib/i18n";

export type PopupTone = "approved" | "order" | "credit";

type PopupMessage = {
  title: string;
  body: string;
  tone: PopupTone;
  /** Stay open until the visitor acknowledges with the OK button. */
  requireAction?: boolean;
};

type QueuedPopup = PopupMessage & { id: number };

type PopupContextValue = {
  showPopup: (message: PopupMessage) => void;
};

const PopupContext = createContext<PopupContextValue | null>(null);

// Set as inline animationDuration on the card so the JS timers and the CSS
// keyframes can never drift apart.
const ANIMATION_MS = 560;
const HOLD_MS = 4800;

type State = {
  queue: QueuedPopup[];
  current: QueuedPopup | null;
  phase: "enter" | "exit";
};

type Action =
  | { type: "show"; item: QueuedPopup }
  | { type: "advance" }
  | { type: "finish" }
  | { type: "dismiss" };

const initialState: State = { queue: [], current: null, phase: "enter" };

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "show":
      if (state.current) {
        return { ...state, queue: [...state.queue, action.item] };
      }
      return { ...state, current: action.item, phase: "enter" };
    case "advance":
      return state.current ? { ...state, phase: "exit" } : state;
    case "dismiss":
      return state.current && state.phase !== "exit"
        ? { ...state, phase: "exit" }
        : state;
    case "finish": {
      if (!state.current) return state;
      const [next, ...queue] = state.queue;
      return { queue, current: next ?? null, phase: "enter" };
    }
  }
}

/**
 * Popups for the notifications that deserve attention: account approval and
 * order updates. Each card slides in from the right, holds, and slides out to
 * the left (mirrored in RTL). Messages are queued so a burst of updates never
 * stacks cards on top of each other.
 */
export function PopupProvider({ children }: { children: ReactNode }) {
  const { t, dir } = useI18n();
  const [state, dispatch] = useReducer(reducer, initialState);
  const nextId = useRef(0);
  const cardRef = useRef<HTMLDivElement>(null);

  const showPopup = useCallback((message: PopupMessage) => {
    nextId.current += 1;
    dispatch({ type: "show", item: { ...message, id: nextId.current } });
  }, []);

  const { current, phase } = state;

  useEffect(() => {
    if (!current || current.requireAction) return;
    const exiting = phase === "exit";
    const timer = setTimeout(
      () => dispatch(exiting ? { type: "finish" } : { type: "advance" }),
      exiting ? ANIMATION_MS : HOLD_MS,
    );
    return () => clearTimeout(timer);
  }, [current, phase]);

  // Corner notifications close when the visitor clicks outside them.
  useEffect(() => {
    if (!current || current.requireAction) return;
    function handlePointerDown(event: PointerEvent) {
      const target = event.target as Node | null;
      if (target && cardRef.current?.contains(target)) return;
      dispatch({ type: "dismiss" });
    }
    document.addEventListener("pointerdown", handlePointerDown, true);
    return () =>
      document.removeEventListener("pointerdown", handlePointerDown, true);
  }, [current]);

  const value = useMemo(() => ({ showPopup }), [showPopup]);
  const exiting = phase === "exit";

  return (
    <PopupContext.Provider value={value}>
      {children}

      {current && (
        <div
          className="pointer-events-none fixed inset-x-0 top-20 z-[70] flex justify-end overflow-x-clip px-3 sm:px-5"
          aria-live="polite"
        >
          <div
            ref={cardRef}
            role="status"
            style={{ animationDuration: `${ANIMATION_MS}ms` }}
            className={`notification-popup pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-xl border bg-card/95 p-4 text-card-foreground shadow-2xl shadow-foreground/10 backdrop-blur ${
              current.tone === "approved"
                ? "border-emerald-500/40"
                : current.tone === "credit"
                  ? "border-amber-500/40"
                  : "border-sky-500/40"
            } ${exiting ? "notification-popup-exit" : "notification-popup-enter"} ${
              dir === "rtl" ? "notification-popup-rtl" : ""
            }`}
          >
            <span
              className={`grid size-9 shrink-0 place-items-center rounded-lg ${
                current.tone === "approved"
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                  : current.tone === "credit"
                    ? "bg-amber-500/15 text-amber-600 dark:text-amber-300"
                    : "bg-sky-500/15 text-sky-600 dark:text-sky-300"
              }`}
            >
              {current.tone === "approved" ? (
                <CheckCircle2 className="size-5" />
              ) : current.tone === "credit" ? (
                <Wallet className="size-5" />
              ) : (
                <Package className="size-5" />
              )}
            </span>

            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-medium uppercase tracking-wide text-muted-foreground">
                {t("notifications.title")}
              </p>
              <p className="mt-0.5 text-sm font-semibold text-foreground">
                {current.title}
              </p>
              {current.body && (
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  {current.body}
                </p>
              )}
            </div>

            {current.requireAction ? (
              <button
                type="button"
                onClick={() => dispatch({ type: "dismiss" })}
                className="btn-animate shrink-0 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground hover:bg-primary/90"
              >
                {t("notifications.ok")}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => dispatch({ type: "dismiss" })}
                aria-label={t("notifications.dismiss")}
                className="btn-animate -me-1 -mt-1 grid size-7 shrink-0 place-items-center rounded-md text-muted-foreground outline-none transition-colors hover:bg-foreground/5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40"
              >
                <X className="size-3.5" />
              </button>
            )}
          </div>
        </div>
      )}
    </PopupContext.Provider>
  );
}

export function useNotificationPopup() {
  const context = useContext(PopupContext);
  if (!context) {
    return { showPopup: () => undefined };
  }
  return context;
}
