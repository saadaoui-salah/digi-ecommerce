import Link from "next/link";

// The mark on its own — no wordmark — so the header stays compact.
const LIGHT = "/dps-logo/dps-mark.svg";
const DARK = "/dps-logo/dps-mark-on-dark.svg";

export function Logo({
  href = "/",
  inverse = false,
}: {
  href?: string;
  inverse?: boolean;
}) {
  // On dark surfaces (or dark mode) use the on-dark variant.
  const onDarkSrc = DARK;
  const lightSrc = inverse ? DARK : LIGHT;
  return (
    <Link href={href} dir="ltr" className="group inline-flex items-center">
      {/* Light background */}
      <img
        src={lightSrc}
        alt="DPS"
        className={`h-8 w-auto transition-transform duration-200 group-hover:scale-105 ${inverse ? "" : "dark:hidden"}`}
      />
      {/* Dark background / dark mode */}
      <img
        src={onDarkSrc}
        alt="DPS"
        className={`hidden h-8 w-auto transition-transform duration-200 group-hover:scale-105 ${inverse ? "" : "dark:block"}`}
      />
    </Link>
  );
}
