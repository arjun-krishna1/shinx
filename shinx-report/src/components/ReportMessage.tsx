import type { LucideIcon } from "lucide-react";
import "./ReportMessage.css";

interface ReportMessageProps {
  heading: string;
  description?: string;
  icon?: LucideIcon;
  compact?: boolean;
}

/** The text carries the result even when the optional icon is unavailable. */
export default function ReportMessage({
  heading,
  description,
  icon: Icon,
  compact,
}: ReportMessageProps) {
  return (
    <div role="status" className="shinx-report-message" data-compact={compact}>
      {Icon && <Icon size={compact ? 20 : 24} aria-hidden="true" />}
      <h3>{heading}</h3>
      {description && <p>{description}</p>}
    </div>
  );
}
