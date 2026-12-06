import { forwardRef } from 'react';
import type { ButtonHTMLAttributes, ReactNode } from 'react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md';

const VARIANTS: Record<Variant, string> = {
  primary: 'bg-accent text-accent-ink hover:bg-accent-hover active:bg-accent-hover border border-transparent font-bold',
  secondary: 'bg-surface text-ink hover:bg-surface-hover border border-control font-medium',
  ghost: 'bg-transparent text-muted hover:text-ink hover:bg-surface border border-transparent',
  danger: 'bg-transparent text-danger hover:bg-danger hover:text-canvas border border-danger font-medium',
};

const SIZES: Record<Size, string> = {
  sm: 'h-8 px-3 text-dense gap-2 rounded-sm',
  md: 'h-10 px-4 text-body gap-2 rounded-md',
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  icon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'sm', icon, className = '', children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      className={`inline-flex items-center justify-center whitespace-nowrap transition-colors duration-fast active:translate-y-px active:brightness-95 disabled:cursor-not-allowed disabled:opacity-40 ${VARIANTS[variant]} ${SIZES[size]} ${className}`}
      {...rest}
    >
      {icon}
      {children}
    </button>
  );
});

interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  label: string;
  active?: boolean;
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, active = false, className = '', children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={active}
      className={`relative inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-sm border transition-colors duration-fast after:absolute after:-inset-1.5 after:content-[''] disabled:cursor-not-allowed disabled:opacity-40 ${
        active
          ? 'border-accent bg-accent text-accent-ink'
          : 'border-transparent text-muted hover:border-control hover:bg-surface hover:text-ink'
      } ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
});

export function Panel({ title, action, children, className = '' }: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`border-b border-border ${className}`}>
      <div className="flex h-10 items-center justify-between px-4">
        <h2 className="vs-label">{title}</h2>
        {action}
      </div>
      <div className="px-4 pb-4">{children}</div>
    </section>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-2 flex items-center justify-between gap-2">
        <span className="text-caption text-ink">{label}</span>
        {hint && <span className="text-micro text-muted">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

export function Toggle({ checked, onChange, label, disabled = false }: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <label className="flex min-h-11 cursor-pointer items-center justify-between gap-4 text-dense text-ink">
      <span>{label}</span>
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        className="h-4 w-4 shrink-0 accent-[var(--accent)]"
      />
    </label>
  );
}

export function StatusDot({ tone }: { tone: 'idle' | 'busy' | 'success' | 'warning' | 'error' }) {
  const colors = {
    idle: 'var(--muted)',
    busy: 'var(--accent)',
    success: 'var(--success)',
    warning: 'var(--warning)',
    error: 'var(--danger)',
  };
  return (
    <span
      aria-hidden="true"
      className={`inline-block h-2 w-2 rounded-pill ${tone === 'busy' ? 'animate-pulse' : ''}`}
      style={{ background: colors[tone] }}
    />
  );
}

export function EmptyState({ icon, title, body, action }: {
  icon: ReactNode;
  title: string;
  body: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-3 px-8 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-md border border-border text-muted">
        {icon}
      </div>
      <div>
        <h3 className="text-h3 font-bold text-ink">{title}</h3>
        <p className="mx-auto mt-1 max-w-sm text-dense text-muted">{body}</p>
      </div>
      {action}
    </div>
  );
}
