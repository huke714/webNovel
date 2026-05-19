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
        <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path
            d="M4 18C8 10 11 6 12 6s4 4 8 12"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <circle cx="12" cy="6" r="2" fill="currentColor" />
          <path
            d="M12 8v4M9 14l3 3 3-3"
            stroke="currentColor"
            strokeWidth="1.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity="0.55"
          />
        </svg>
      </span>
      <span className="site-brand-text">世界线编辑器</span>
    </Link>
  );
}
