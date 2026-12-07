"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  LockKeyhole,
  Package,
  Search,
  ShieldCheck,
  Sparkles,
  User,
  Wallet,
  Zap,
} from "lucide-react";

import { CharacterCarousel } from "@/components/character-carousel";
import { PendingApproval } from "@/components/account-gate";
import {
  CategoryRail,
  CategoryRailSkeleton,
} from "@/components/category-rail";
import { ProductCard } from "@/components/product-card";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { useSession } from "@/components/use-session";
import { ProductGridSkeleton } from "@/components/skeletons";
import { WhatsAppIcon } from "@/components/whatsapp-icon";
import {
  api,
  type Category,
  type Paginated,
  type Product,
} from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const steps = [
  { icon: User, title: "home.step1Title", copy: "home.step1Copy" },
  { icon: Search, title: "home.step2Title", copy: "home.step2Copy" },
  { icon: Package, title: "home.step3Title", copy: "home.step3Copy" },
  { icon: Zap, title: "home.step4Title", copy: "home.step4Copy" },
] as const;

const highlights = [
  {
    icon: ShieldCheck,
    title: "home.vettedTitle",
    copy: "home.vettedCopy",
  },
  {
    icon: Zap,
    title: "home.twoDeliveryTitle",
    copy: "home.twoDeliveryCopy",
  },
  {
    icon: Wallet,
    title: "home.oneAccountTitle",
    copy: "home.oneAccountCopy",
  },
] as const;

type CatalogState = {
  userId: number;
  status: "ready" | "error";
  categories: Category[];
};

type DealsState = {
  userId: number;
  status: "ready" | "error";
  products: Product[];
};

/** Width of the text after each character, in the line's own font. */
function measureGlyphWidths(line: HTMLElement, text: string): number[] {
  const style = getComputedStyle(line);
  const probe = document.createElement("span");
  probe.style.cssText = [
    "position:absolute",
    "visibility:hidden",
    "white-space:nowrap",
    `font-family:${style.fontFamily}`,
    `font-size:${style.fontSize}`,
    `font-weight:${style.fontWeight}`,
    `letter-spacing:${style.letterSpacing}`,
    `direction:${style.direction}`,
    `unicode-bidi:${style.unicodeBidi}`,
  ].join(";");
  line.appendChild(probe);

  const chars = Array.from(text);
  const widths = chars.map((_, index) => {
    probe.textContent = chars.slice(0, index + 1).join("");
    return probe.getBoundingClientRect().width;
  });

  probe.remove();
  return widths;
}

/** Keyframes with one stop per character, so no glyph is revealed halfway. */
function buildTypingKeyframes(first: number[], second: number[]): string {
  const last = (widths: number[]) => widths[widths.length - 1] ?? 0;
  const pct = (value: number) => `${value.toFixed(4)}%`;
  const px = (value: number) => `${value.toFixed(1)}px`;
  const full1 = last(first);
  const full2 = last(second);

  // One line at a time: line 1 types, holds and deletes, then line 2 does the
  // same. The two windows never overlap, so only one hero line is visible.
  const line1TypeEnd = 13;
  const line1HoldEnd = 40;
  const line1DeleteEnd = 52;
  const line2TypeEnd = 65;
  const line2HoldEnd = 92;

  const line1 = ["0% { width: 0px; }"];
  first.forEach((width, index) => {
    line1.push(
      `${pct((line1TypeEnd * (index + 1)) / first.length)} { width: ${px(width)}; }`,
    );
  });
  line1.push(`${pct(line1HoldEnd - 0.01)} { width: ${px(full1)}; }`);
  for (let i = 1; i <= first.length; i += 1) {
    line1.push(
      `${pct(line1HoldEnd + ((line1DeleteEnd - line1HoldEnd) * i) / first.length)} { width: ${px(first[first.length - i])}; }`,
    );
  }
  line1.push(`${pct(line1DeleteEnd)}, 100% { width: 0px; }`);

  const line2 = [
    "0% { width: 0px; }",
    `${pct(line1DeleteEnd - 0.01)} { width: 0px; }`,
  ];
  second.forEach((width, index) => {
    line2.push(
      `${pct(line1DeleteEnd + ((line2TypeEnd - line1DeleteEnd) * (index + 1)) / second.length)} { width: ${px(width)}; }`,
    );
  });
  line2.push(`${pct(line2HoldEnd - 0.01)} { width: ${px(full2)}; }`);
  for (let i = 1; i <= second.length; i += 1) {
    line2.push(
      `${pct(line2HoldEnd + ((100 - line2HoldEnd) * i) / second.length)} { width: ${px(second[second.length - i])}; }`,
    );
  }
  line2.push("100% { width: 0px; }");

  const caret = ["0% { inset-inline-start: 0px; }"];
  first.forEach((width, index) => {
    caret.push(
      `${pct((line1TypeEnd * (index + 1)) / first.length)} { inset-inline-start: ${px(width)}; }`,
    );
  });
  caret.push(`${pct(line1HoldEnd - 0.01)} { inset-inline-start: ${px(full1)}; }`);
  for (let i = 1; i <= first.length; i += 1) {
    caret.push(
      `${pct(line1HoldEnd + ((line1DeleteEnd - line1HoldEnd) * i) / first.length)} { inset-inline-start: ${px(first[first.length - i])}; }`,
    );
  }
  caret.push(`${pct(line1DeleteEnd)} { inset-inline-start: 0px; }`);
  second.forEach((width, index) => {
    caret.push(
      `${pct(line1DeleteEnd + ((line2TypeEnd - line1DeleteEnd) * (index + 1)) / second.length)} { inset-inline-start: ${px(width)}; }`,
    );
  });
  caret.push(`${pct(line2HoldEnd - 0.01)} { inset-inline-start: ${px(full2)}; }`);
  for (let i = 1; i <= second.length; i += 1) {
    caret.push(
      `${pct(line2HoldEnd + ((100 - line2HoldEnd) * i) / second.length)} { inset-inline-start: ${px(second[second.length - i])}; }`,
    );
  }
  caret.push("100% { inset-inline-start: 0px; }");

  return [
    `@keyframes hero-line-1 {${line1.join("")}}`,
    `@keyframes hero-line-2 {${line2.join("")}}`,
    `@keyframes hero-caret-x {${caret.join("")}}`,
  ].join("\n");
}

export default function HomePage() {
  const { t } = useI18n();
  const { user, checkingSession, signOut } = useSession();
  const title1 = t("home.title1");
  const title2 = t("home.title2");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const line1Ref = useRef<HTMLSpanElement>(null);
  const line2Ref = useRef<HTMLSpanElement>(null);
  const [typingCss, setTypingCss] = useState("");

  // The animation itself is pure CSS: this only measures the glyphs once and
  // writes per-character keyframes, so each step reveals exactly one letter.
  useEffect(() => {
    const heading = headingRef.current;
    const first = line1Ref.current;
    const second = line2Ref.current;
    if (!heading || !first || !second) return;

    const measure = () => {
      setTypingCss(
        buildTypingKeyframes(
          measureGlyphWidths(first, title1),
          measureGlyphWidths(second, title2),
        ),
      );
    };

    measure();
    heading.classList.add("is-ready");
    void document.fonts.ready.then(measure);
    window.addEventListener("resize", measure);
    return () => {
      window.removeEventListener("resize", measure);
      heading.classList.remove("is-ready");
    };
  }, [title1, title2]);

  const [catalog, setCatalog] = useState<CatalogState | null>(null);
  const [deals, setDeals] = useState<DealsState | null>(null);

  // Guests are cached under 0, signed-in visitors under their user id, so
  // switching accounts still refetches. Nothing is trusted until the session
  // check finishes, otherwise a guest fetch could race the real user.
  const viewerId = user?.id ?? 0;
  const catalogForUser =
    !checkingSession && catalog?.userId === viewerId ? catalog : null;
  const categories = catalogForUser?.categories ?? [];
  const catalogLoading = catalogForUser === null;
  const catalogError = catalogForUser?.status === "error";

  const dealsForUser =
    !checkingSession && deals?.userId === viewerId ? deals : null;
  const dealProducts = dealsForUser?.products ?? [];
  const dealsLoading = dealsForUser === null;
  // Guests can browse deals; a signed-in account that is not approved yet
  // still sees the pending-approval notice instead.
  const canBrowseDeals = !checkingSession && (!user || user.is_approved);

  const handleSignOut = useCallback(async () => {
    setCatalog(null);
    setDeals(null);
    await signOut();
  }, [signOut]);

  useEffect(() => {
    if (checkingSession) return;
    const ownerId = user?.id ?? 0;
    let cancelled = false;

    api<Paginated<Category>>("/categories/")
      .then((categoryData) => {
        if (!cancelled) {
          setCatalog({
            userId: ownerId,
            status: "ready",
            categories: categoryData.results,
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setCatalog({
            userId: ownerId,
            status: "error",
            categories: [],
          });
        }
      });

    api<Paginated<Product>>("/products/?promoted=true")
      .then((dealsData) => {
        if (!cancelled) {
          setDeals({
            userId: ownerId,
            status: "ready",
            products: dealsData.results,
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setDeals({ userId: ownerId, status: "error", products: [] });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [user, checkingSession]);

  return (
    <div className="flex min-h-screen flex-col">
      <style>{typingCss}</style>
      <SiteHeader user={user} onSignOut={handleSignOut} />

      <main className="flex-1">
        <section className="relative overflow-hidden border-b border-border">
          <div className="bg-grid pointer-events-none absolute inset-0" />
          <div className="pointer-events-none absolute -top-40 left-1/2 h-96 w-[46rem] -translate-x-1/2 rounded-full bg-sky-500/10 blur-[120px] dark:bg-sky-600/20" />

          <div className="relative mx-auto grid w-full max-w-6xl items-center gap-10 px-5 py-20 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,36rem)] lg:gap-12 lg:px-12 lg:py-28 xl:px-20">
            <div>
              <span className="inline-flex items-center gap-2 rounded-lg border border-border bg-card/70 px-3 py-1.5 text-xs text-muted-foreground">
                <span className="size-1.5 rounded-full bg-emerald-500" />
                {t("home.badge")}
              </span>

              <h1
                ref={headingRef}
                className="hero-typing mt-6 max-w-3xl font-heading text-4xl leading-[1.05] font-semibold tracking-tight text-foreground sm:text-5xl lg:text-6xl xl:max-w-5xl"
              >
                <span ref={line1Ref} className="hero-line hero-line-1">
                  {title1}
                </span>
                <span
                  ref={line2Ref}
                  className="hero-line hero-line-2 bg-gradient-to-r from-blue-700 via-sky-600 to-cyan-500 bg-clip-text text-transparent dark:from-sky-300 dark:via-cyan-300 dark:to-teal-200"
                >
                  {title2}
                </span>
                <span className="hero-caret" aria-hidden="true" />
              </h1>

              <p className="mt-6 max-w-2xl text-base leading-7 text-muted-foreground xl:max-w-[46rem]">
                {t("home.copy")}
              </p>

              <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                <Link
                  href="/catalog"
                  className="btn-animate group/btn inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-primary px-6 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
                >
                  {t("home.browseCatalog")}
                  <ArrowRight className="size-4 transition-transform duration-200 group-hover/btn:translate-x-0.5 rtl:rotate-180 rtl:group-hover/btn:-translate-x-0.5" />
                </Link>
                {!user && !checkingSession && (
                  <Link
                    href="/auth"
                    className="gradient-border-cta btn-animate inline-flex h-11 items-center justify-center gap-2 rounded-lg border border-border px-6 text-sm font-medium text-foreground hover:border-foreground/25 hover:bg-card"
                  >
                    {t("home.createAccount")}
                  </Link>
                )}
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-muted-foreground">
                {[
                  t("home.perkFree"),
                  t("home.perkNoSubs"),
                  t("home.perkSecure"),
                ].map((item) => (
                  <span key={item} className="inline-flex items-center gap-1.5">
                    <Check className="size-3.5 text-emerald-600 dark:text-emerald-400" />
                    {item}
                  </span>
                ))}
              </div>
            </div>

            <div className="relative lg:justify-self-end">
              <CharacterCarousel />
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-6xl px-5 sm:px-8 lg:px-12 xl:px-20">
            <dl className="grid grid-cols-1 divide-y divide-border border-t border-border sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              {highlights.map(({ icon: Icon, title, copy }, index) => (
                <div
                  key={title}
                  className={`flex items-start gap-3 py-5 pe-4 sm:px-6 sm:first:ps-0 ${index === 0 ? "scroll-card-left" : index === 1 ? "scroll-card-bottom" : "scroll-card-right"}`}
                >
                  <Icon className="mt-0.5 size-4 shrink-0 text-sky-500 dark:text-sky-300" />
                  <div>
                    <dt className="text-sm font-medium text-foreground">
                      {t(title)}
                    </dt>
                    <dd className="mt-0.5 text-xs leading-5 text-muted-foreground">
                      {t(copy)}
                    </dd>
                  </div>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <section
          id="how"
          className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-8 lg:py-24"
        >
          <div className="max-w-2xl">
            <p className="text-[11px] font-medium tracking-[0.22em] text-sky-700 uppercase dark:text-sky-300">
              {t("home.howEyebrow")}
            </p>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
              {t("home.howTitle")}
            </h2>
            <p className="mt-3 text-sm leading-6 text-muted-foreground">
              {t("home.howCopy")}
            </p>
          </div>

          <div className="mt-10 grid gap-4 sm:grid-cols-2">
            {steps.map(({ icon: Icon, title, copy }, index) => (
              <div
                key={title}
                className={`group relative overflow-hidden rounded-2xl border border-border bg-card p-6 transition-colors hover:border-foreground/20 ${index % 2 === 0 ? "scroll-card-left" : "scroll-card-right"}`}
              >
                <div className="absolute end-5 top-5 font-mono text-xs text-muted-foreground/60">
                  0{index + 1}
                </div>
                <div className="grid size-11 place-items-center rounded-xl bg-gradient-to-br from-sky-500/15 to-cyan-500/15 text-sky-700 ring-1 ring-sky-500/20 ring-inset transition-transform duration-200 group-hover:scale-105 dark:text-sky-300 dark:ring-white/10">
                  <Icon className="size-5" />
                </div>
                <h3 className="mt-5 text-base font-medium tracking-tight text-foreground">
                  {t(title)}
                </h3>
                <p className="mt-1.5 max-w-sm text-sm leading-6 text-muted-foreground">
                  {t(copy)}
                </p>
              </div>
            ))}
          </div>

          <div className="scroll-card-bottom mt-4 flex flex-col gap-5 rounded-2xl border border-sky-500/20 bg-sky-500/[0.06] p-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-4">
              <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-sky-500/15 text-sky-700 ring-1 ring-sky-500/20 ring-inset dark:text-sky-300">
                <Sparkles className="size-5" />
              </div>
              <div>
                <h3 className="text-base font-medium tracking-tight text-foreground">
                  {t("home.customTitle")}
                </h3>
                <p className="mt-1 max-w-xl text-sm leading-6 text-muted-foreground">
                  {t("home.customCopy")}
                </p>
              </div>
            </div>
            <a
              href="https://wa.me/213794909201"
              target="_blank"
              rel="noopener noreferrer"
              className="btn-animate group/btn inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border bg-card px-5 text-sm font-medium text-foreground hover:border-foreground/25 hover:bg-surface-muted"
            >
              <WhatsAppIcon className="size-4" />
              {t("home.customCta")}
            </a>
          </div>
        </section>

        <section id="catalog" className="border-t border-border bg-surface-muted">
          <div className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-8 lg:py-24">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div className="max-w-2xl">
                <p className="text-[11px] font-medium tracking-[0.22em] text-sky-700 uppercase dark:text-sky-300">
                  {t("home.catalogEyebrow")}
                </p>
                <h2 className="mt-3 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
                  {t("home.catalogTitle")}
                </h2>
                <p className="mt-3 text-sm leading-6 text-muted-foreground">
                  {checkingSession
                    ? t("home.checkingSession")
                    : user
                      ? t("home.welcomeBack", {
                          name: user.first_name || user.username,
                        })
                      : t("home.guestCopy")}
                </p>
              </div>

              {user && (
                <div className="flex shrink-0 items-center gap-2 rounded-xl border border-border bg-card px-4 py-3 text-sm">
                  <Wallet className="size-4 text-sky-600 dark:text-sky-300" />
                  <span className="text-muted-foreground">
                    {t("common.credit")}
                  </span>
                  <span className="font-semibold text-foreground">
                    {user.free_spend && Number(user.credit) === 0
                      ? t("credits.unlimited")
                      : `${Number(user.credit).toFixed(2)} DA`}
                  </span>
                </div>
              )}
            </div>

            {checkingSession ? (
              <CategoryRailSkeleton className="mt-9" count={9} />
            ) : user && !user.is_approved ? (
              <div className="mt-10">
                <PendingApproval />
              </div>
            ) : catalogLoading ? (
              <CategoryRailSkeleton className="mt-9" count={9} />
            ) : catalogError ? (
              <div className="mt-9 rounded-xl border border-destructive/25 bg-destructive/10 px-5 py-6 text-sm text-destructive">
                {t("home.catalogError")}
              </div>
            ) : (
              <>
                <CategoryRail categories={categories} className="mt-9" />

                {/* Browsing is public; only buying needs an account, so the
                    locked treatment is a CTA next to the catalog, not a wall
                    in front of it. */}
                {!user && (
                  <div className="mt-6 flex flex-col gap-3 rounded-xl border border-border bg-card px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <p className="flex items-center gap-2 text-sm text-muted-foreground">
                      <LockKeyhole className="size-4 shrink-0 text-sky-600 dark:text-sky-300" />
                      {t("home.guestCtaCopy")}
                    </p>
                    <div className="flex shrink-0 gap-2">
                      <Link
                        href="/auth"
                        className="btn-animate inline-flex h-9 items-center justify-center rounded-lg border border-border px-4 text-sm font-medium text-foreground hover:border-foreground/25 hover:bg-surface-muted"
                      >
                        {t("home.signInCta")}
                      </Link>
                      <Link
                        href="/auth"
                        className="btn-animate inline-flex h-9 items-center justify-center rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
                      >
                        {t("home.createAccountCta")}
                      </Link>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </section>

        {canBrowseDeals && dealsLoading && (
          <section className="border-t border-border">
            <div className="mx-auto w-full max-w-6xl px-5 py-16 sm:px-8 lg:py-20">
              <ProductGridSkeleton
                count={3}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
              />
            </div>
          </section>
        )}

        {canBrowseDeals && dealProducts.length > 0 && (
          <section className="border-t border-border">
            <div className="mx-auto w-full max-w-6xl px-5 py-16 sm:px-8 lg:py-20">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
                <div className="max-w-2xl">
                  <p className="text-[11px] font-medium tracking-[0.22em] text-amber-700 uppercase dark:text-amber-300">
                    {t("home.dealsEyebrow")}
                  </p>
                  <h2 className="mt-3 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
                    {t("home.dealsTitle")}
                  </h2>
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    {t("home.dealsCopy")}
                  </p>
                </div>
                <Link
                  href="/catalog"
                  className="btn-animate group/btn inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border bg-card px-5 text-sm font-medium text-foreground hover:border-foreground/25 hover:bg-surface-muted"
                >
                  {t("home.allProducts")}
                  <ArrowRight className="size-4 transition-transform duration-200 group-hover/btn:translate-x-0.5 rtl:rotate-180 rtl:group-hover/btn:-translate-x-0.5" />
                </Link>
              </div>

              <div className="mt-9 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {dealProducts.map((product) => (
                  <ProductCard key={product.id} product={product} />
                ))}
              </div>
            </div>
          </section>
        )}

        <section className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-8">
          <div className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-blue-700 via-sky-600 to-cyan-500 px-6 py-14 text-center sm:px-12">
            <div className="pointer-events-none absolute -top-24 -right-16 size-64 rounded-full bg-white/10 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-28 -left-10 size-64 rounded-full bg-cyan-200/20 blur-3xl" />

            <div className="relative">
              <p className="text-[11px] font-medium tracking-[0.22em] text-white/70 uppercase">
                {t("home.ctaEyebrow")}
              </p>
              <h2 className="mx-auto mt-3 max-w-2xl text-3xl font-semibold tracking-tight text-white sm:text-4xl">
                {t("home.ctaTitle")}
              </h2>
              <p className="mx-auto mt-3 max-w-xl text-sm leading-6 text-white/80">
                {user ? t("home.ctaCopySignedIn") : t("home.ctaCopy")}
              </p>
              <Link
                href={user ? "/catalog" : "/auth"}
                className="banner-cta btn-animate group/btn mt-7 inline-flex h-11 items-center gap-2 rounded-lg bg-white px-6 text-sm font-semibold text-[#070b18] hover:bg-white/90"
              >
                {user ? t("home.ctaButtonSignedIn") : t("home.ctaButton")}
                <ArrowRight className="size-4 transition-transform duration-200 group-hover/btn:translate-x-0.5 rtl:rotate-180 rtl:group-hover/btn:-translate-x-0.5" />
              </Link>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter />
    </div>
  );
}
