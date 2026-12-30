const MAX_BODY = 1024 * 1024;
const NO_STORE = { "cache-control": "no-store" };

function fail(status: number, detail: string) {
	return Response.json({ detail }, { status, headers: NO_STORE });
}

async function proxy(request: Request) {
	const { pathname, search } = new URL(request.url);
	const segments = pathname.split("/").slice(2);
	if (!segments.every((segment) => /^[A-Za-z0-9_-]+$/.test(segment))) {
		return fail(404, "Not found");
	}

	const tooLarge = () => fail(413, "Pedido demasiado grande.");
	if (Number(request.headers.get("content-length")) > MAX_BODY)
		return tooLarge();
	// shortcut: a body without content-length is read whole before the 1 MB check,
	// fine while the host caps bodies; count it as a stream on a host that does not.
	const body = await request.arrayBuffer();
	if (body.byteLength > MAX_BODY) return tooLarge();

	const headers = new Headers({ "ngrok-skip-browser-warning": "1" });
	for (const name of ["authorization", "content-type"]) {
		const value = request.headers.get(name);
		if (value) headers.set(name, value);
	}

	// Without API_URL outside development the address is relative, so fetch fails.
	const api = (
		process.env.API_URL ||
		(process.env.NODE_ENV === "development" ? "http://127.0.0.1:8001" : "")
	).replace(/\/+$/, "");
	const signal = AbortSignal.timeout(120_000);
	// Only fixed words are logged: an error's text can hold the API address.
	const unavailable = (reason: string) => {
		const status = reason === "timeout" ? 504 : 502;
		console.error(`proxy ${status} ${request.method} ${pathname} ${reason}`);
		return fail(
			status,
			status === 504
				? "A API demorou demasiado a responder."
				: "A API não está a responder. Tenta daqui a pouco.",
		);
	};

	try {
		const answer = await fetch(`${api}/${segments.join("/")}${search}`, {
			method: request.method,
			headers,
			body: body.byteLength ? body : undefined,
			redirect: "manual",
			cache: "no-store",
			signal,
		});
		const content = await answer.arrayBuffer();
		if (answer.status === 204) {
			return new Response(null, { status: 204, headers: NO_STORE });
		}
		if (answer.status >= 300 && answer.status < 400) {
			return unavailable("redirect");
		}
		const type = answer.headers.get("content-type") ?? "";
		if (type.split(";")[0].trim().toLowerCase() !== "application/json") {
			return unavailable("not-json");
		}
		return new Response(content, {
			status: answer.status,
			headers: { ...NO_STORE, "content-type": type },
		});
	} catch {
		return unavailable(signal.aborted ? "timeout" : "unreachable");
	}
}

export {
	proxy as DELETE,
	proxy as GET,
	proxy as PATCH,
	proxy as POST,
	proxy as PUT,
};
