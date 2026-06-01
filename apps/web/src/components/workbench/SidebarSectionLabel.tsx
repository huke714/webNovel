"use client";

type Props = {
  children: string;
  collapsed?: boolean;
};

export function SidebarSectionLabel({ children, collapsed }: Props) {
  if (collapsed) return null;
  return (
    <div className="sidebar__section-label" role="presentation">
      {children}
    </div>
  );
}
