import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI网文小说生成器",
  description: "可控、连贯、可成长的AI网文写作助手",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
