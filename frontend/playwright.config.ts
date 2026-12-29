import { defineConfig, devices } from '@playwright/test'

// another port allows a second run at the same time
const PORT = Number(process.env.E2E_PORT ?? 8123)

export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  fullyParallel: true,
  workers: 4,
  forbidOnly: Boolean(process.env.CI),
  reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1400, height: 800 } },
  projects: [
    { name: 'firefox', use: { ...devices['Desktop Firefox'], viewport: { width: 1400, height: 800 } } },
    { name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1400, height: 800 } } },
  ],
  // the built UI under the real server, so that the Content-Security-Policy is tested too
  webServer: {
    command: `npm run build && cd .. && uv run python frontend/e2e/serve.py ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    timeout: 180_000,
    reuseExistingServer: false,
  },
})
