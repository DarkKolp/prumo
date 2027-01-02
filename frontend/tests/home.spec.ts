import { expect, test } from "@playwright/test";

test("home page shows the title and the login, with no errors and no scroll", async ({
	page,
}) => {
	const problems: string[] = [];
	page.on("console", (message) => {
		if (message.type() === "error") problems.push(`console: ${message.text()}`);
	});
	page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));

	const phone = { width: 375, height: 812 };
	await page.setViewportSize(phone);
	// Errors raised once React starts can arrive after the texts are visible.
	await page.goto("/", { waitUntil: "networkidle" });

	await expect(page).toHaveTitle("Prumo");
	await expect(
		page.getByRole("heading", { level: 1, name: "Prumo" }),
	).toBeVisible();
	await expect(page.getByLabel("Email")).toBeVisible();
	await expect(page.getByLabel("Password")).toBeVisible();
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
	await expect(page.getByRole("alert").filter({ hasText: /./ })).toHaveCount(0);
	expect(problems).toEqual([]);

	const scroll = await page.evaluate(() => ({
		width: document.documentElement.scrollWidth,
		height: document.documentElement.scrollHeight,
	}));
	expect(scroll.width).toBeLessThanOrEqual(phone.width);
	expect(scroll.height).toBeLessThanOrEqual(phone.height);
});

test("the page background follows the device's colour scheme", async ({
	page,
}) => {
	await page.goto("/");
	const brightness = async (colorScheme: "light" | "dark") => {
		await page.emulateMedia({ colorScheme });
		const colour = await page
			.locator("body")
			.evaluate((body) => getComputedStyle(body).backgroundColor);
		const [red, green, blue] = (colour.match(/\d+/g) ?? []).map(Number);
		return red + green + blue;
	};
	expect(await brightness("light")).toBeGreaterThan(await brightness("dark"));
});
