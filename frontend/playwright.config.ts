import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
	testDir: "tests",
	forbidOnly: !!process.env.CI,
	reporter: "list",
	use: { baseURL: "http://localhost:3100", screenshot: "off", video: "off" },
	projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
	webServer: {
		command: "pnpm start --port 3100",
		url: "http://localhost:3100",
		reuseExistingServer: false,
	},
});
