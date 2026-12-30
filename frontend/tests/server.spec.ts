// What the running server cannot show: the 120 s limit, the log, and the choice
// of address. The handler and the config are called here, in the test's process.
import { expect, test } from "@playwright/test";
import {
	PHASE_DEVELOPMENT_SERVER,
	PHASE_PRODUCTION_BUILD,
	PHASE_PRODUCTION_SERVER,
} from "next/constants";
import { GET } from "../app/api/[...path]/route";
import config from "../next.config";

const real = {
	env: { ...process.env },
	fetch: globalThis.fetch,
	timeout: AbortSignal.timeout,
	error: console.error,
};
let logged: string[] = [];

test.beforeEach(() => {
	logged = [];
	console.error = (line: string) => logged.push(line);
});

test.afterEach(() => {
	process.env = { ...real.env };
	globalThis.fetch = real.fetch;
	AbortSignal.timeout = real.timeout;
	console.error = real.error;
});

const ask = (path: string) =>
	GET(new Request(`http://next.example/api/${path}`));

test("an API slower than 120 s is a 504", async () => {
	const limits: number[] = [];
	AbortSignal.timeout = (ms) => {
		limits.push(ms);
		return real.timeout.call(AbortSignal, 100);
	};
	process.env.API_URL = "http://127.0.0.1:3101";
	const response = await ask("slow?secret=invented");
	expect(limits).toEqual([120_000]);
	expect(response.status).toBe(504);
	expect(await response.json()).toEqual({
		detail: "A API demorou demasiado a responder.",
	});
	expect(logged).toEqual(["proxy 504 GET /api/slow timeout"]);
});

test("the log has the method, the path and a fixed reason only", async () => {
	process.env.API_URL = "http://127.0.0.1:3101";
	await ask("drop?secret=invented");
	await ask("html");
	await ask("redirect");
	expect(logged).toEqual([
		"proxy 502 GET /api/drop unreachable",
		"proxy 502 GET /api/html not-json",
		"proxy 502 GET /api/redirect redirect",
	]);
});

for (const [mode, address] of [
	["development", "http://127.0.0.1:8001/spaces"],
	// A relative address, which `fetch` refuses on a server.
	["production", "/spaces"],
]) {
	test(`without API_URL, ${mode} asks for ${address}`, async () => {
		Object.assign(process.env, { NODE_ENV: mode, API_URL: "" });
		const asked: string[] = [];
		globalThis.fetch = async (input) => {
			asked.push(String(input));
			return Response.json({});
		};
		await ask("spaces");
		expect(asked).toEqual([address]);
	});
}

test("a slash at the end of API_URL changes nothing", async () => {
	const asked: string[] = [];
	globalThis.fetch = async (input) => {
		asked.push(String(input));
		return Response.json({});
	};
	for (const address of [
		"https://api.example.com",
		"https://api.example.com/",
	]) {
		process.env.API_URL = address;
		await ask("spaces");
	}
	expect(asked).toEqual([
		"https://api.example.com/spaces",
		"https://api.example.com/spaces",
	]);
});

test("build and start stop without an http API_URL, dev does not", () => {
	// As under `next`, whatever this process was started with.
	for (const address of [undefined, "", "api.example.com", "ftp://x.example"]) {
		delete process.env.API_URL;
		if (address !== undefined) process.env.API_URL = address;
		for (const phase of [PHASE_PRODUCTION_BUILD, PHASE_PRODUCTION_SERVER]) {
			expect(() => config(phase)).toThrow("API_URL");
		}
		expect(() => config(PHASE_DEVELOPMENT_SERVER)).not.toThrow();
	}
	process.env.API_URL = "https://api.example.com";
	expect(() => config(PHASE_PRODUCTION_BUILD)).not.toThrow();
});
