import "@/styles/workbench.css";

export default function WorkbenchLayout({ children }: { children: React.ReactNode }) {
  return <div className="workbench-route">{children}</div>;
}
