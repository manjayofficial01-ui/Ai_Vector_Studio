/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: 'var(--canvas)',
        panel: 'var(--panel)',
        surface: 'var(--surface)',
        'surface-hover': 'var(--surface-hover)',
        border: 'var(--border-subtle)',
        control: 'var(--border-control)',
        ink: 'var(--ink)',
        muted: 'var(--muted)',
        accent: 'var(--accent)',
        'accent-hover': 'var(--accent-hover)',
        danger: 'var(--danger)',
        warning: 'var(--warning)',
        success: 'var(--success)',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
      fontSize: {
        // micro and caption share 12px intentionally: micro is metadata,
        // caption is field and status copy. Keep the alias for role clarity.
        micro: ['12px', '1.45'],
        caption: ['12px', '1.45'],
        dense: ['14px', '1.45'],
        // body and lead share 16px intentionally: body is prose, lead is
        // emphasized UI copy. Do not use both in the same hierarchy tier.
        body: ['16px', '1.5'],
        lead: ['16px', '1.5'],
        h3: ['20px', '1.25'],
        h2: ['24px', '1.2'],
        h1: ['32px', '1.15'],
      },
      borderRadius: {
        micro: '2px',
        sm: '4px',
        md: '8px',
        lg: '12px',
        pill: '9999px',
      },
      boxShadow: {
        e1: '0 1px 2px oklch(var(--shadow-tint) / 0.08)',
        e2: '0 4px 8px oklch(var(--shadow-tint) / 0.10)',
        e3: '0 8px 24px oklch(var(--shadow-tint) / 0.12)',
      },
      transitionDuration: {
        fast: '120ms',
        base: '200ms',
        slow: '320ms',
      },
      animation: {
        pulse: 'vsPulse 1.2s ease-in-out infinite',
      },
      keyframes: {
        vsPulse: {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.45' },
        },
      },
    },
  },
  plugins: [],
};
