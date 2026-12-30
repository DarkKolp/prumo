import { expect, test } from "@playwright/test";

test("home page shows the title and the sentence, with no errors and no scroll", async ({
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
	await expect(
		page.getByText("A nova versão do Prumo está a ser construída aqui."),
	).toBeVisible();
	expect(problems).toEqual([]);

	const scroll = await page.evaluate(() => ({
		width: document.documentElement.scrollWidth,
		height: document.documentElement.scrollHeight,
	}));
	expect(scroll.width).toBeLessThanOrEqual(phone.width);
	expect(scroll.height).toBeLessThanOrEqual(phone.height);
});
