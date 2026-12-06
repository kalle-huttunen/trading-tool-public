interface PagePlaceholderProps {
  title: string;
  subtitle?: string;
}

export function PagePlaceholder({ title, subtitle }: PagePlaceholderProps) {
  return (
    <div className="space-y-2">
      <h1 className="text-2xl font-semibold text-text">{title}</h1>
      {subtitle ? <p className="text-text-muted">{subtitle}</p> : null}
      <p className="text-text-faint text-sm">Coming soon.</p>
    </div>
  );
}
