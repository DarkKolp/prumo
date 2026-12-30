import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
	testDir: "tests",
	forbidOnly: !!process.env.CI,
	reporter: "list",
	use: { baseURL: "http://localhost:3100", screenshot: "off", video: "off" },
	projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
	webServer: [
		{
			command: "pnpm start --port 3100",
			url: "http://localhost:3100",
			env: { API_URL: "http://127.0.0.1:3101" },
			reuseExistingServer: false,
		},
		{
			command: "node tests/fake-api.ts",
			url: "http://127.0.0.1:3101/health",
			reuseExistingServer: false,
		},
	],
});
