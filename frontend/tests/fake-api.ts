// Stands in for the API: playwright.config.ts starts it with `node` on port 3101.
import { createServer, type ServerResponse } from "node:http";
import type { components } from "../lib/api-types";

type Schemas = components["schemas"];

const config: Schemas["ConfigOut"] = {
	supabase_url: "https://supabase.example",
	supabase_publishable_key: "invented-publishable-key",
};
const spaces: Schemas["SpaceOut"][] = [
	{ id: 1, name: "Casa da Praia", kind: "shared" },
	{ id: 2, name: `Horta${"abobrinha".repeat(12)}`, kind: "personal" },
];
// Every path asked for, so a test can prove that a request never got here.
const seen: string[] = [];

function send(
	response: ServerResponse,
	status: number,
	body: unknown,
	headers: Record<string, string> = {},
) {
	response.writeHead(status, {
		"content-type": "application/json",
		...headers,
	});
	response.end(typeof body === "string" ? body : JSON.stringify(body));
}

createServer(async (request, response) => {
	const url = new URL(request.url ?? "/", "http://127.0.0.1:3101");
	if (url.pathname === "/seen") {
		const marker = url.searchParams.get("marker") ?? "";
		return send(
			response,
			200,
			seen.filter((path) => path.includes(marker)),
		);
	}
	seen.push(request.url ?? "");
	const chunks: Buffer[] = [];
	for await (const chunk of request) chunks.push(chunk);
	const body = Buffer.concat(chunks);

	switch (url.pathname) {
		case "/health":
			return send(response, 200, { status: "ok" });
		case "/config":
			return send(response, 200, config);
		case "/spaces":
			return request.headers.authorization === "Bearer invented-access-token"
				? send(response, 200, spaces)
				: send(response, 401, { detail: "Invented: sign in first." });
		case "/no-content":
			response.writeHead(204);
			return response.end();
		case "/html":
			return send(response, 200, "<h1>Invented page</h1>", {
				"content-type": "text/html",
			});
		case "/redirect":
			return send(response, 302, "{}", {
				location: `/echo${url.search}`,
			});
		case "/broken":
			return send(response, 500, "Internal Server Error", {
				"content-type": "text/plain",
			});
		case "/invalid":
			return send(response, 422, { detail: [{ msg: "Field required" }] });
		case "/cookie":
			return send(
				response,
				200,
				{ ok: true },
				{
					"set-cookie": "session=invented",
					"x-extra": "invented",
					"access-control-allow-origin": "*",
					"cache-control": "public, max-age=600",
				},
			);
		case "/drop":
			return request.socket.destroy();
		case "/slow":
			return setTimeout(() => send(response, 200, { slow: true }), 3000);
		default:
			return send(response, 200, {
				method: request.method,
				path: url.pathname,
				query: url.search,
				headers: request.headers,
				length: body.length,
				body: body.toString("base64"),
			});
	}
}).listen(3101, "127.0.0.1");
