"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

export default function WorldRedirectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  useEffect(() => {
    router.replace(`/books/${id}/bible?tab=world`);
  }, [id, router]);
  return <p style={{ padding: "2rem", color: "var(--muted)" }}>正在跳转到设定...</p>;
}
