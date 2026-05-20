import Link from "next/link";

type Props = {
  href?: string;
  compact?: boolean;
};

export function SiteBrand({ href = "/", compact = false }: Props) {
  return (
    <Link
      href={href}
      className={`site-brand${compact ? " site-brand--compact" : ""}`}
      title="世界线编辑器 — 首页"
    >
      <span className="site-brand-mark" aria-hidden>
        <svg viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="3" y="3" width="26" height="26" rx="8" fill="currentColor" opacity="0.12" />
          <path
            d="M6 20.5C10.5 13 14.5 11 18 13.5C21 15.7 23.5 15.2 26 10"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <path
            d="M6 11.5C10 15.5 13.5 16.4 17 14.1C20.8 11.6 23.5 13.8 26 21"
            stroke="currentColor"
            strokeWidth="1.25"
            strokeLinecap="round"
            opacity="0.55"
          />
          <circle cx="18" cy="13.5" r="2.1" fill="currentColor" />
          <circle cx="26" cy="10" r="1.4" fill="currentColor" opacity="0.75" />
          <circle cx="6" cy="20.5" r="1.2" fill="currentColor" opacity="0.55" />
        </svg>
      </span>
      <span className="site-brand-text">世界线编辑器</span>
    </Link>
  );
}
