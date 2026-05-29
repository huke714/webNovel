"use client";

import { WorkbenchErrorBoundary } from "@/components/workbench/WorkbenchErrorBoundary";

type Props = {
  label: string;
  children: React.ReactNode;
};

export function PaneErrorBoundary({ label, children }: Props) {
  return <WorkbenchErrorBoundary label={label}>{children}</WorkbenchErrorBoundary>;
}
