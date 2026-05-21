"use client";

import { AiHub } from "@/components/AiHub";
import { AppTopBar } from "@/components/AppTopBar";
import { RequireAuth } from "@/components/RequireAuth";

export default function AiSettingsPage() {
  return (
    <RequireAuth>
      <div className="ai-settings-page">
        <AppTopBar backHref="/dashboard" backLabel="← 书架" />
        <div className="page-head">
          <h1>AI 接入设置</h1>
          <p>配置模型密钥、指定主创作与评审 AI，并测试连接</p>
        </div>
        <AiHub />
      </div>
    </RequireAuth>
  );
}
