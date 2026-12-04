/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: '#0a0c0f', panel: '#10141a', panel2: '#141922', line: '#1e2530', line2: '#2a3340',
        ink: '#e7ecf3', mute: '#8b97a8', dim: '#5d6877',
        accent: '#34d399', violet: '#8b7cf6', sky: '#4f9cf9', amber: '#f5b544', rose: '#f0657a',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'Cascadia Code', 'Consolas', 'monospace'],
      },
      keyframes: { pulseRing: { '0%': { boxShadow: '0 0 0 0 rgba(52,211,153,.5)' }, '100%': { boxShadow: '0 0 0 10px rgba(52,211,153,0)' } } },
      animation: { pulseRing: 'pulseRing 1.6s ease-out infinite' },
    },
  },
  plugins: [],
}
