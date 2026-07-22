import { GlassCard } from "@/components/ui/GlassCard";

type CardProps = React.HTMLAttributes<HTMLDivElement> & {
  interactive?: boolean;
  padding?: boolean;
};

export function Card({ children, className, interactive, padding = true, ...props }: CardProps) {
  return (
    <GlassCard interactive={interactive} padding={padding} className={className} {...props}>
      {children}
    </GlassCard>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex items-start justify-between gap-3">
      <div>
        <h3 className="section-title">{title}</h3>
        {subtitle && <p className="section-subtitle mt-0.5">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}
