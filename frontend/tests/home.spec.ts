import { expect, test } from "@playwright/test";

test("home page shows the title and the sentence, with no errors", async ({
	page,
}) => {
	const problems: string[] = [];
	page.on("console", (message) => {
		if (message.type() === "error") problems.push(`console: ${message.text()}`);
	});
	page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));

	await page.goto("/");

	await expect(page).toHaveTitle("Prumo");
	await expect(
		page.getByRole("heading", { level: 1, name: "Prumo" }),
	).toBeVisible();
	await expect(
		page.getByText("A nova versão do Prumo está a ser construída aqui."),
	).toBeVisible();
	expect(problems).toEqual([]);
});
