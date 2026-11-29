/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        paytm: {
          blue: "#00b9f5",
          dark: "#0f4a8a",
        }
      }
    },
  },
  plugins: [],
}
