/** Paleta tomada del Gestor Documental del GAD Municipal San Miguel de Ibarra */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Montserrat', 'system-ui', 'sans-serif'] },
      colors: {
        primary: { DEFAULT: '#b3121f', deep: '#7f0c16', soft: '#fbeaec' },
        secondary: '#d4343f',
        accent: { DEFAULT: '#e4132a', hover: '#b3121f', soft: '#fdecee' },
        'surface-dark': { DEFAULT: '#1f2429', soft: '#2b3238' },
        'bg-light': '#f5f6fa',
      },
    },
  },
  plugins: [],
}
