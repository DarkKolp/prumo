import createClient from "openapi-fetch";
import type { components, paths } from "./api-types";
import { getSupabase } from "./auth";

export type Schemas = components["schemas"];

// Every call that needs a session. /config, which does not, is asked in auth.ts.
export const api = createClient<paths>({ baseUrl: "/api" });

async function currentToken() {
	const supabase = await getSupabase();
	const { data } = (await supabase?.auth.getSession()) ?? {};
	return data?.session?.access_token;
}

api.use({
	async onRequest({ request }) {
		// Read for each request: a page left open gets the refreshed token.
		const token = await currentToken();
		// Never sent without one: the 401 that follows must not sign anyone out.
		if (!token) throw new Error("no session");
		request.headers.set("authorization", `Bearer ${token}`);
	},
	async onResponse({ request, response }) {
		if (response.status !== 401) return;
		const token = await currentToken();
		// Someone may have signed in since: only the refused session ends.
		if (request.headers.get("authorization") === `Bearer ${token}`) {
			const supabase = await getSupabase();
			void supabase?.auth.signOut({ scope: "local" });
		}
	},
});

export class ApiError extends Error {
	constructor(readonly status: number) {
		super(`API answered ${status}`);
	}
}

/** The data of a call, or an ApiError. */
export async function ok<T>(call: Promise<{ data?: T; response: Response }>) {
	const { data, response } = await call;
	if (!response.ok) throw new ApiError(response.status);
	return data as T;
}
