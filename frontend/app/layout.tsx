import type { Metadata } from "next";
import {
  Geist,
  Geist_Mono,
  Noto_Sans_Arabic,
  Oxanium,
} from "next/font/google";

import { PopupProvider } from "@/components/notification-popup";
import { ReferralCapture } from "@/components/referral-capture";
import { SessionProvider } from "@/components/use-session";
import { ToastProvider } from "@/components/toast";
import { I18nProvider } from "@/lib/i18n";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const arabic = Noto_Sans_Arabic({
  variable: "--font-arabic",
  subsets: ["arabic"],
  display: "swap",
});

const oxanium = Oxanium({
  variable: "--font-oxanium",
  subsets: ["latin", "latin-ext"],
  display: "swap",
});

const SITE_NAME = "Digi";
const SITE_TITLE = "Digi - Digital products, delivered instantly";
const SITE_DESCRIPTION =
  "A curated marketplace for digital products. Buy instantly or request custom work, all from one account.";
const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL ||
  (process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : "http://localhost:3000");
const OG_IMAGE = "/dps-logo/dps-profile-picture.png";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  applicationName: SITE_NAME,
  title: { default: SITE_TITLE, template: `%s · ${SITE_NAME}` },
  description: SITE_DESCRIPTION,
  keywords: ["digital products", "Digi", "instant delivery", "marketplace"],
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    url: SITE_URL,
    images: [{ url: OG_IMAGE, width: 1200, height: 1200, alt: SITE_NAME }],
  },
  twitter: {
    card: "summary_large_image",
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: [OG_IMAGE],
  },
  icons: {
    icon: [
      { url: "/icon.svg", type: "image/svg+xml" },
      { url: "/favicon.ico", sizes: "32x32" },
    ],
    apple: [{ url: "/apple-icon.png", sizes: "180x180", type: "image/png" }],
    shortcut: "/favicon.ico",
  },
  // iOS / Apple home-screen + iMessage rich-link configs.
  appleWebApp: {
    capable: true,
    title: SITE_NAME,
    statusBarStyle: "default",
  },
  formatDetection: { telephone: false },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      data-scroll-behavior="smooth"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} ${arabic.variable} ${oxanium.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        {/*
          Theme bootstrap: runs while the HTML is still parsing (before first
          paint) so there is no flash. A saved choice wins; otherwise the
          system preference decides, and keeps deciding until the visitor
          toggles the switch themselves.
        */}
        <input id="theme-dark" type="checkbox" className="sr-only" />
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){var box=document.getElementById("theme-dark");if(!box)return;var saved=null;try{saved=localStorage.getItem("theme")}catch(e){}function apply(value){saved=value;try{saved?localStorage.setItem("theme",value):localStorage.removeItem("theme")}catch(e){}}if(saved==="dark"){box.checked=true}else if(saved==="light"){box.checked=false}else{box.checked=window.matchMedia("(prefers-color-scheme: dark)").matches}box.addEventListener("change",function(){apply(box.checked?"dark":"light")});var query=window.matchMedia("(prefers-color-scheme: dark)");query.addEventListener("change",function(event){if(!saved)box.checked=event.matches})})();`,
          }}
        />
        <I18nProvider>
          <ToastProvider>
            <PopupProvider>
              <SessionProvider>
                <ReferralCapture />
                {children}
              </SessionProvider>
            </PopupProvider>
          </ToastProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
