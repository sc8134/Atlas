/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        'bg-base': '#0a0f1e',
        'bg-surface': '#0f172a',
        'bg-elevated': '#141e33',
        'bg-sidebar': '#070d1a',
        'bg-inset': '#0d1f3c',
        'border-atlas': '#1e3a5f',
        'accent-amber': '#f59e0b',
        'accent-cyan': '#06b6d4',
        'accent-green': '#10b981',
        'accent-red': '#ef4444',
        'text-primary': '#f1f5f9',
        'text-secondary': '#94a3b8',
        'text-muted': '#475569',
        'text-dim': '#334155',
      },
      fontFamily: {
        heading: ['"Space Grotesk"', 'sans-serif'],
        body: ['Inter', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      backgroundImage: {
        'card-gradient': 'linear-gradient(135deg, #111827 0%, #0f1829 100%)',
      },
    },
  },
  plugins: [],
}
