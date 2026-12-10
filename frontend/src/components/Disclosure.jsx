export default function Disclosure({ title, hint, defaultOpen = false, children, className = '' }) {
  return <details className={`tool-disclosure ${className}`} open={defaultOpen || undefined}>
    <summary><span>{title}</span>{hint && <span className="hint">{hint}</span>}</summary>
    <div className="disclosure-content">{children}</div>
  </details>;
}
