import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";

export function EmptyState({ icon: Icon = AlertCircle, title, children }) {
  return (
    <div className="empty-state">
      <Icon size={26} />
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  );
}

export function Notice({ type = "info", children }) {
  const Icon = type === "success" ? CheckCircle2 : AlertCircle;
  return <div className={`notice notice-${type}`}><Icon size={16} />{children}</div>;
}

export function LoadingLine({ children = "正在加载..." }) {
  return <div className="loading-line"><Loader2 size={16} className="spin" />{children}</div>;
}
