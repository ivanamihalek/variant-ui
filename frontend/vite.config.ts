import { svelte } from '@sveltejs/vite-plugin-svelte'
import { defineConfig } from 'vitest/config'
import { helpPlugin } from './helpPlugin.ts'

export default defineConfig({
  plugins: [helpPlugin(), svelte()],
  // the server's Content-Security-Policy forbids inline scripts and `data:` images
  build: { assetsInlineLimit: 0, modulePreload: { polyfill: false } },
  // the user guide and its glossary are outside this directory
  server: { fs: { allow: ['..'] }, proxy: { '/api': process.env.VARIANT_UI_API ?? 'http://127.0.0.1:8000' } },
  test: { include: ['src/**/*.test.ts'] },
})
