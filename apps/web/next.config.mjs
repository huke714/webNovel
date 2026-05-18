/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  transpilePackages: ["@webnovel/shared"],
  // /api/* 由 src/app/api/[...path]/route.ts 代理（支持长耗时 LLM 请求，避免 rewrite 默认超时 500）
};

export default nextConfig;
