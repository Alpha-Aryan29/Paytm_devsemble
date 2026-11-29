/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        paytm: {
          blue: '#00BAF2',
          blueHover: '#00A3D7',
          navy: '#002970',
          navyDark: '#001C50',
          royal: '#0F4A8A',
          sky: '#E8F8FD',
          cyanLight: '#DEF6FD',
          teal: '#008489',
          green: '#00B562',
          gold: '#FF9E00',
          bg: '#F4F7FC',
          ink: '#0F172A',
        },
        blinkit: {
          yellow: '#00BAF2',
          yellowLight: '#E8F8FD',
          green: '#002970',
          greenDark: '#001C50',
          greenSoft: '#F0F9FE',
          ink: '#0F172A',
          bg: '#F4F7FC',
        },
      },
    },
  },
  plugins: [],
}
