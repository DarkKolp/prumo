import {
	type BrowserContext,
	expect,
	type Page,
	type Route,
	test,
} from "@playwright/test";

// The real supabase-js runs; only the answers from this invented address are faked.
const SUPABASE = "https://supabase.example";
// The one token the fake API accepts.
const TOKEN = "invented-access-token";
const STORED = "sb-supabase-auth-token";
const ENDED = "A sessão acabou. Entra outra vez.";
const UNREACHABLE = "Não consegui ligar ao Prumo.";

function answer(route: Route, status: number, body?: unknown) {
	return route.fulfill({
		status,
		headers: { "access-control-allow-origin": "*" },
		contentType: "application/json",
		body: body === undefined ? "" : JSON.stringify(body),
	});
}

const user = {
	id: "00000000-0000-4000-8000-000000000001",
	aud: "authenticated",
	email: "rita@example.com",
};

// Answers sign-in, refresh, sign-out and "who am I", and keeps what was asked.
async function fakeSupabase(
	target: Page | BrowserContext,
	tokenFor: (email?: string) => string = () => TOKEN,
	person = user,
) {
	const asked: URL[] = [];
	await target.route(`${SUPABASE}/**`, (route) => {
		const url = new URL(route.request().url());
		asked.push(url);
		if (url.pathname.endsWith("/logout")) return answer(route, 204);
		if (url.pathname.endsWith("/user")) return answer(route, 200, person);
		return answer(route, 200, {
			access_token: tokenFor(route.request().postDataJSON()?.email),
			refresh_token: "invented-refresh-token",
			token_type: "bearer",
			expires_in: 3600,
			expires_at: Math.floor(Date.now() / 1000) + 3600,
			user: person,
		});
	});
	return asked;
}

async function submit(page: Page, email = "rita@example.com") {
	await page.getByLabel("Email").fill(email);
	await page.getByLabel("Password").fill("invented-password");
	await page.getByRole("button", { name: "Entrar" }).click();
}

async function signIn(page: Page) {
	await page.goto("/");
	await submit(page);
	await expect(signedIn(page)).toBeVisible();
}

const signedIn = (page: Page) =>
	page.getByRole("listitem").filter({ hasText: "Casa da Praia" });
// Next.js keeps an empty alert of its own on every page.
const alert = (page: Page) => page.getByRole("alert").filter({ hasText: /./ });
const stored = (page: Page) =>
	page.evaluate((key) => localStorage.getItem(key), STORED);
const change = (page: Page, values: Record<string, unknown>) =>
	page.evaluate(
		([key, next]) => {
			const session = JSON.parse(localStorage.getItem(key) ?? "{}");
			localStorage.setItem(
				key,
				JSON.stringify({ ...session, ...JSON.parse(next) }),
			);
		},
		[STORED, JSON.stringify(values)],
	);
const expire = (page: Page) =>
	change(page, { expires_at: Math.floor(Date.now() / 1000) - 60 });

test("says it is loading until the configuration arrives", async ({ page }) => {
	let release = () => {};
	const held = new Promise<void>((resolve) => {
		release = resolve;
	});
	await page.route("**/api/config", async (route) => {
		await held;
		await route.continue();
	});
	await page.goto("/");
	await expect(page.getByRole("status")).toHaveText("A carregar…");
	release();
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
});

test("a wrong pair says so and keeps the form", async ({ page }) => {
	await page.route(`${SUPABASE}/**`, (route) =>
		answer(route, 400, {
			code: 400,
			error_code: "invalid_credentials",
			msg: "Invalid login credentials",
		}),
	);
	await page.goto("/");
	await submit(page);
	await expect(alert(page)).toHaveText("Email ou password errados.");
	await expect(page.getByRole("button", { name: "Entrar" })).toBeEnabled();
});

for (const [name, fail] of [
	[
		"a server error",
		(route: Route) => answer(route, 500, { msg: "Invented failure" }),
	],
	["no connection", (route: Route) => route.abort()],
] as const) {
	test(`${name} at sign-in asks to try again`, async ({ page }) => {
		await page.route(`${SUPABASE}/**`, fail);
		await page.goto("/");
		await submit(page);
		await expect(alert(page)).toHaveText(
			"Não consegui entrar. Tenta outra vez.",
		);
		await expect(page.getByRole("button", { name: "Entrar" })).toBeEnabled();
	});
}

test("signing in lists the spaces, a reload keeps them, and nothing goes elsewhere", async ({
	page,
}) => {
	const origins = new Set<string>();
	page.on("request", (request) => origins.add(new URL(request.url()).origin));
	const asked = await fakeSupabase(page);

	await signIn(page);
	await expect(page.getByRole("listitem")).toHaveText([
		"Casa da PraiaOutras pessoas também veem",
		/^Horta(abobrinha){12}Só tu vês$/,
	]);
	await page.reload();
	await expect(signedIn(page)).toBeVisible();

	await page.getByRole("button", { name: "Sair" }).click();
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
	await expect.poll(() => stored(page)).toBeNull();
	// Leaving must not look like a session that ran out.
	await expect(alert(page)).toHaveCount(0);
	const logout = asked.filter((url) => url.pathname.endsWith("/logout"));
	expect(logout.map((url) => url.search)).toEqual(["?scope=local"]);
	await page.reload();
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
	await expect(signedIn(page)).toHaveCount(0);

	expect([...origins].sort()).toEqual(["http://localhost:3100", SUPABASE]);
});

for (const width of [375, 1280]) {
	test(`signed in at ${width}px there is no sideways scroll and no error`, async ({
		page,
	}) => {
		const problems: string[] = [];
		page.on("console", (message) => {
			if (message.type() === "error") problems.push(message.text());
		});
		page.on("pageerror", (error) => problems.push(error.message));
		await page.setViewportSize({ width, height: 812 });
		await fakeSupabase(page);
		await signIn(page);
		await page.waitForLoadState("networkidle");
		expect(
			await page.evaluate(() => document.documentElement.scrollWidth),
		).toBeLessThanOrEqual(width);
		expect(problems).toEqual([]);
	});
}

test("a refused refresh ends the session", async ({ page }) => {
	await fakeSupabase(page);
	await signIn(page);
	await expire(page);
	await page.route(`${SUPABASE}/auth/v1/token*`, (route) =>
		answer(route, 400, {
			code: 400,
			error_code: "refresh_token_not_found",
			msg: "Invalid Refresh Token",
		}),
	);
	await page.reload();
	await expect(alert(page)).toHaveText(ENDED);
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
});

test("a 401 from the API ends the session in this browser", async ({
	page,
}) => {
	const asked = await fakeSupabase(page);
	await signIn(page);
	await change(page, { access_token: "invented-refused-token" });
	await page.reload();
	await expect(alert(page)).toHaveText(ENDED);
	await expect.poll(() => stored(page)).toBeNull();
	expect(
		asked.filter((url) => url.pathname.endsWith("/logout"))[0].search,
	).toBe("?scope=local");
});

for (const path of ["config", "spaces"]) {
	test(`an API that is down at /${path} keeps the session`, async ({
		page,
	}) => {
		await fakeSupabase(page);
		await signIn(page);
		await page.route(`**/api/${path}`, (route) =>
			answer(route, 502, { detail: "Invented" }),
		);
		await page.reload();
		await expect(alert(page)).toHaveText(UNREACHABLE);
		expect(await stored(page)).toContain(TOKEN);
		await page.unroute(`**/api/${path}`);
		await page.getByRole("button", { name: "Tentar outra vez" }).click();
		await expect(signedIn(page)).toBeVisible();
	});
}

test("an unreachable Supabase keeps the session", async ({ page }) => {
	await fakeSupabase(page);
	await signIn(page);
	await expire(page);
	const down = (route: Route) => route.abort();
	await page.route(`${SUPABASE}/**`, down);
	// supabase-js retries for about 26 s, so its clock is driven by hand.
	await page.clock.install();
	await page.reload();
	await expect(async () => {
		await page.clock.runFor(5000);
		await expect(alert(page)).toHaveText(UNREACHABLE, { timeout: 100 });
	}).toPass();
	expect(await stored(page)).toContain("invented-refresh-token");
	await page.unroute(`${SUPABASE}/**`, down);
	await page.getByRole("button", { name: "Tentar outra vez" }).click();
	await expect(signedIn(page)).toBeVisible();
});

test("a configuration without Supabase values says so", async ({ page }) => {
	await page.route("**/api/config", (route) =>
		answer(route, 200, {
			supabase_url: null,
			supabase_publishable_key: null,
		}),
	);
	await page.goto("/");
	await expect(alert(page)).toHaveText("O login não está configurado na API.");
	await expect(page.getByLabel("Email")).toHaveCount(0);
});

test("a token in the address does not sign anyone in", async ({ page }) => {
	const asked = await fakeSupabase(page);
	await page.goto(
		`/#access_token=${TOKEN}&refresh_token=invented&expires_in=3600&token_type=bearer&type=invite`,
		{ waitUntil: "networkidle" },
	);
	await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
	await expect(signedIn(page)).toHaveCount(0);
	expect(await stored(page)).toBeNull();
	expect(asked).toEqual([]);
});

function hold() {
	let release = () => {};
	const held = new Promise<void>((resolve) => {
		release = resolve;
	});
	return { held, release };
}

const people = {
	ana: { token: "invented-ana-token", space: "Sótão da Ana" },
	rui: { token: "invented-rui-token", space: "Oficina do Rui" },
};
const spacesOf = (person: keyof typeof people) => [
	{ id: 1, name: people[person].space, kind: "personal" },
];

for (const [name, status, body] of [
	["spaces", 200, spacesOf("ana")],
	["a 401", 401, { detail: "Invented" }],
	["a 502", 502, { detail: "Invented" }],
] as const) {
	test(`Ana's late answer, ${name}, never reaches Rui's session`, async ({
		context,
		page,
	}) => {
		await fakeSupabase(context, (email) =>
			email === "ana@example.com" ? people.ana.token : people.rui.token,
		);
		const ana = hold();
		const rui = hold();
		const asked: string[] = [];
		await page.route("**/api/spaces", async (route) => {
			const { authorization } = route.request().headers();
			const isAna = authorization === `Bearer ${people.ana.token}`;
			asked.push(isAna ? "ana" : "rui");
			await (isAna ? ana : rui).held;
			await answer(route, isAna ? status : 200, isAna ? body : spacesOf("rui"));
		});
		await page.goto("/");
		// Records Ana's space even if it is on screen for one frame only.
		await page.evaluate((space) => {
			new MutationObserver(() => {
				if (document.body.textContent?.includes(space)) {
					document.body.dataset.leaked = "yes";
				}
			}).observe(document.body, {
				subtree: true,
				childList: true,
				characterData: true,
			});
		}, people.ana.space);
		await submit(page, "ana@example.com");
		await expect.poll(() => asked).toEqual(["ana"]);

		const other = await context.newPage();
		await other.route("**/api/spaces", (route) =>
			answer(route, 200, spacesOf("ana")),
		);
		await other.goto("/");
		await other.getByRole("button", { name: "Sair" }).click();
		await expect(alert(page)).toHaveText(ENDED);

		await submit(page, "rui@example.com");
		await expect.poll(() => asked).toEqual(["ana", "rui"]);
		const late = page.waitForResponse("**/api/spaces");
		ana.release();
		await (await late).finished();
		// Nothing on screen should change, so there is nothing to wait for.
		await page.waitForTimeout(500);
		await expect(page.getByRole("status")).toHaveText("A carregar…");
		await expect(alert(page)).toHaveCount(0);
		expect(await stored(page)).toContain(people.rui.token);

		rui.release();
		await expect(page.getByRole("listitem")).toHaveText([
			`${people.rui.space}Só tu vês`,
		]);
		await expect(page.locator("body")).not.toHaveAttribute("data-leaked");
		expect(await stored(page)).toContain(people.rui.token);
	});
}

test('"Sair" holds "Entrar" until the session is gone, even with Supabase unreachable', async ({
	page,
}) => {
	await page.clock.install();
	await fakeSupabase(page);
	await signIn(page);
	await expire(page);
	await page.route(`${SUPABASE}/**`, (route) => route.abort());
	await page.getByRole("button", { name: "Sair" }).click();
	const enter = page.getByRole("button", { name: "Entrar" });
	await expect(enter).toBeDisabled();
	await expect(async () => {
		await page.clock.runFor(5000);
		await expect(enter).toBeEnabled({ timeout: 100 });
	}).toPass();
	expect(await stored(page)).toBeNull();
	await expect(alert(page)).toHaveCount(0);
});

test("Perfil shows who signed in and is marked as the current page", async ({
	page,
}) => {
	await fakeSupabase(page);
	await signIn(page);
	await expect(page).toHaveURL("/perfil");
	await expect(
		page.getByRole("heading", { level: 1, name: "Perfil" }),
	).toBeVisible();
	await expect(page.getByRole("main")).toContainText(
		"Entraste comorita@example.com",
	);
	await expect(
		page
			.getByRole("navigation", { name: "Principal" })
			.getByRole("link", { name: "Perfil" }),
	).toHaveAttribute("aria-current", "page");
});

for (const width of [375, 1280]) {
	test(`a very long email and space name cause no sideways scroll at ${width}px`, async ({
		page,
	}) => {
		const email = `${"abobrinha".repeat(12)}@example.com`;
		await page.setViewportSize({ width, height: 812 });
		await fakeSupabase(page, undefined, { ...user, email });
		await signIn(page);
		await expect(page.getByText(email)).toBeVisible();
		await expect(page.getByText(/^Horta(abobrinha){12}$/)).toBeVisible();
		expect(
			await page.evaluate(() => document.documentElement.scrollWidth),
		).toBeLessThanOrEqual(width);
	});
}
