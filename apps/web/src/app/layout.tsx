import type { Metadata } from "next";
import { AuthProvider } from "@/components/AuthProvider";
import { ThemeProvider } from "@/components/ThemeProvider";
import { ThemeScript } from "@/components/ThemeScript";
import "./globals.css";

export const metadata: Metadata = {
  title: "世界线编辑器 — 读不如写",
  description: "读不如写，动笔的你就是下一个江南！在无数可能的分叉里，书写属于你的故事线。",
  openGraph: {
    title: "世界线编辑器 — 读不如写",
    description: "读不如写，动笔的你就是下一个江南！在无数可能的分叉里，书写属于你的故事线。",
    siteName: "世界线编辑器",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" data-theme="system" suppressHydrationWarning>
      <head>
        <ThemeScript />
      </head>
      <body>
        <ThemeProvider>
          <AuthProvider>{children}</AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
