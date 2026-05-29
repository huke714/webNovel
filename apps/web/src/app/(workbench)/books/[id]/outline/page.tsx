"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

/** Legacy route — redirects to unified structure page. */
export default function OutlineRedirectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  useEffect(() => {
    router.replace(`/books/${id}/structure`);
  }, [id, router]);

  return <p style={{ padding: "2rem", color: "var(--muted)" }}>正在跳转到结构页...</p>;
}
