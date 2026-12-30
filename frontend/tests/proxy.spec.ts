import { randomUUID } from "node:crypto";
import { request as httpRequest, type IncomingHttpHeaders } from "node:http";
import { expect, test } from "@playwright/test";

const MB = 1024 * 1024;

type Raw = { status: number; headers: IncomingHttpHeaders; body: string };

// `fetch` and Playwright clean a path before sending it; Node's `http` does not.
// Without a content-length header, a body goes out chunked.
function raw(
	path: string,
	options: {
		method?: string;
		headers?: Record<string, string | number>;
		body?: Buffer;
	} = {},
) {
	const { method = "GET", headers, body } = options;
	return new Promise<Raw>((resolve, reject) => {
		const sent = httpRequest(
			{ host: "localhost", port: 3100, path, method, headers },
			(response) => {
				let text = "";
				response.on("data", (chunk) => {
					text += chunk;
				});
				response.on("end", () =>
					resolve({
						status: response.statusCode ?? 0,
						headers: response.headers,
						body: text,
					}),
				);
			},
		);
		sent.on("error", reject);
		// write() before end() is what makes Node chunk the body.
		if (body) sent.write(body);
		sent.end();
	});
}

// Next.js rewrites a query before the proxy sees it (`%20` becomes `+`, repeated
// keys move together), so compare what it says: each key's values, in order.
function parameters(query: string) {
	const read = new URLSearchParams(query);
	read.sort();
	return [...read];
}

// What the fake API was asked for, among the paths that hold the marker.
async function received(marker: string): Promise<string[]> {
	const response = await fetch(`http://127.0.0.1:3101/seen?marker=${marker}`);
	return response.json();
}

for (const method of ["GET", "POST", "PUT", "PATCH", "DELETE"]) {
	test(`${method} reaches the API with its path, query and body`, async ({
		request,
	}) => {
		const data =
			method === "GET" ? undefined : Buffer.from([0, 1, 2, 255, 10, 13]);
		const response = await request.fetch("/api/echo/a_b-1?x=1&y=a%20b&x=2", {
			method,
			data,
		});
		expect(response.status()).toBe(200);
		const sent = await response.json();
		expect(sent).toMatchObject({
			method,
			path: "/echo/a_b-1",
			body: data?.toString("base64") ?? "",
		});
		expect(parameters(sent.query)).toEqual([
			["x", "1"],
			["x", "2"],
			["y", "a b"],
		]);
	});
}

test("only authorization, content-type and the ngrok header go to the API", async ({
	request,
}) => {
	const response = await request.post("/api/echo", {
		headers: {
			authorization: "Bearer invented-token",
			"content-type": "application/x-invented",
			cookie: "secret=invented",
			origin: "https://elsewhere.example",
			referer: "https://elsewhere.example/page",
			"user-agent": "invented-agent",
			"x-custom": "invented",
			"x-forwarded-host": "elsewhere.example",
		},
		data: "hello",
	});
	const { headers } = await response.json();
	expect(headers).toMatchObject({
		authorization: "Bearer invented-token",
		"content-type": "application/x-invented",
		"ngrok-skip-browser-warning": "1",
		host: "127.0.0.1:3101",
	});
	// The rest is what Node's `fetch` adds by itself.
	const allowed = [
		"accept",
		"accept-encoding",
		"accept-language",
		"authorization",
		// Added by `fetch` for `cache: "no-store"`.
		"cache-control",
		"connection",
		"content-length",
		"content-type",
		"host",
		"ngrok-skip-browser-warning",
		"pragma",
		"sec-fetch-mode",
		"user-agent",
	];
	expect(
		Object.keys(headers).filter((name) => !allowed.includes(name)),
	).toEqual([]);
	expect(headers["user-agent"]).not.toBe("invented-agent");
});

test("only the content type comes back, never a cookie or a CORS header", async ({
	request,
}) => {
	const response = await request.get("/api/cookie", {
		headers: { origin: "https://elsewhere.example" },
	});
	expect(await response.json()).toEqual({ ok: true });
	const headers = response.headers();
	expect(headers["content-type"]).toBe("application/json");
	expect(headers["cache-control"]).toBe("no-store");
	expect(headers).not.toHaveProperty("set-cookie");
	expect(headers).not.toHaveProperty("x-extra");
	expect(headers).not.toHaveProperty("access-control-allow-origin");
});

test("a CORS preflight gets no permission and stays in Next.js", async () => {
	const marker = randomUUID();
	const response = await raw(`/api/echo?marker=${marker}`, {
		method: "OPTIONS",
		headers: {
			origin: "https://elsewhere.example",
			"access-control-request-method": "POST",
		},
	});
	expect(response.headers).not.toHaveProperty("access-control-allow-origin");
	expect(await received(marker)).toEqual([]);
});

test("the API's 401 and 422 pass through", async ({ request }) => {
	const unauthorised = await request.get("/api/spaces");
	expect(unauthorised.status()).toBe(401);
	expect(await unauthorised.json()).toEqual({
		detail: "Invented: sign in first.",
	});
	const invalid = await request.post("/api/invalid", { data: {} });
	expect(invalid.status()).toBe(422);
	expect(await invalid.json()).toEqual({
		detail: [{ msg: "Field required" }],
	});
	expect(invalid.headers()["cache-control"]).toBe("no-store");
});

test("a 204 passes as it is", async ({ request }) => {
	const response = await request.delete("/api/no-content");
	expect(response.status()).toBe(204);
	expect(await response.text()).toBe("");
	expect(response.headers()["cache-control"]).toBe("no-store");
});

for (const [name, path] of [
	["HTML", "html"],
	["a plain text 500", "broken"],
	["a redirect", "redirect"],
	["a dropped connection", "drop"],
]) {
	test(`${name} from the API becomes a 502 in JSON`, async ({ request }) => {
		const marker = randomUUID();
		const response = await request.get(`/api/${path}?marker=${marker}`, {
			maxRedirects: 0,
		});
		expect(response.status()).toBe(502);
		expect(response.headers()["content-type"]).toBe("application/json");
		expect(response.headers()["cache-control"]).toBe("no-store");
		expect(response.headers()).not.toHaveProperty("location");
		const text = await response.text();
		expect(JSON.parse(text)).toEqual({
			detail: "A API não está a responder. Tenta daqui a pouco.",
		});
		expect(text).not.toContain("3101");
		// A followed redirect would ask the API a second time, for /echo.
		expect(await received(marker)).toEqual([`/${path}?marker=${marker}`]);
	});
}

test("a slow answer passes", async ({ request }) => {
	const response = await request.get("/api/slow");
	expect(response.status()).toBe(200);
	expect(await response.json()).toEqual({ slow: true });
});

for (const chunked of [false, true]) {
	const how = chunked ? "without" : "with";

	test(`a body over 1 MB ${how} content-length is a 413`, async () => {
		const marker = randomUUID();
		const body = Buffer.alloc(MB + 1, "a");
		const response = await raw(`/api/echo?marker=${marker}`, {
			method: "POST",
			headers: chunked ? {} : { "content-length": body.length },
			body,
		});
		expect(response.status).toBe(413);
		expect(JSON.parse(response.body)).toEqual({
			detail: "Pedido demasiado grande.",
		});
		expect(await received(marker)).toEqual([]);
	});

	test(`a body of exactly 1 MB ${how} content-length passes`, async () => {
		const body = Buffer.alloc(MB, "a");
		const response = await raw("/api/echo", {
			method: "POST",
			headers: chunked ? {} : { "content-length": body.length },
			body,
		});
		expect(response.status).toBe(200);
		expect(JSON.parse(response.body).length).toBe(MB);
	});
}

// Each is sent exactly as written.
for (const path of [
	"/api/x%2fspaces",
	"/api/x%2Fspaces",
	"/api/x/%2e%2e%2fspaces",
	"/api/x%5cspaces",
	"/api/x%5Cspaces",
	"/api/spaces.json",
	"/api/x/.env",
	"/api/x/...",
	"/api/x%2espaces",
	"/api/x/%252e%252e/spaces",
	"/api/x%00spaces",
	"/api/x%20y",
	"/api/x;y",
	"/api/x@elsewhere.example",
	"/api/http:%2f%2felsewhere.example",
]) {
	test(`${path} is a 404 and nothing is sent`, async () => {
		const marker = randomUUID();
		const response = await raw(`${path}?marker=${marker}`);
		expect(response.status).toBe(404);
		expect(await received(marker)).toEqual([]);
	});
}

// Next.js resolves dots and slashes itself, before the proxy runs, so these are
// not all a 404. What matters is what reaches the API: the resolved path when it
// is still under /api, and nothing when it is not.
const SPACES = ["/spaces"];
const NOTHING: string[] = [];
for (const [path, expected] of [
	["/api/x/../spaces", SPACES],
	["/api/x/%2e%2e/spaces", SPACES],
	["/api/x/.%2E/spaces", SPACES],
	["/api/./spaces", SPACES],
	["/api/../spaces", NOTHING],
	["/api/%2e%2e/spaces", NOTHING],
	["/api/x/%2e%2e/%2e%2e/spaces", NOTHING],
	["/api/x\\..\\..\\spaces", NOTHING],
	["/api//elsewhere.example/spaces", NOTHING],
	["/api/\\\\elsewhere.example/spaces", NOTHING],
	["http://elsewhere.example/api/spaces", NOTHING],
	["//elsewhere.example/api/spaces", NOTHING],
] as const) {
	test(`${path} sends the API ${expected[0] ?? "nothing"}`, async () => {
		const marker = randomUUID();
		await raw(`${path}?marker=${marker}`, {
			headers: { "x-forwarded-host": "elsewhere.example" },
		});
		expect(await received(marker)).toEqual(
			expected.map((sent) => `${sent}?marker=${marker}`),
		);
	});
}
