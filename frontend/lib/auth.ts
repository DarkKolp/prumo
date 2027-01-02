import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import createApi from "openapi-fetch";
import type { paths } from "./api-types";

let client: Promise<SupabaseClient | null> | undefined;

// null: the API has no Supabase values. A failure stays until the page reloads.
export function getSupabase() {
	client ??= createApi<paths>({ baseUrl: "/api" })
		.GET("/config")
		.then(({ data: config, response }) => {
			if (!config) throw new Error(`API answered ${response.status}`);
			return config.supabase_url && config.supabase_publishable_key
				? createClient(config.supabase_url, config.supabase_publishable_key, {
						auth: { detectSessionInUrl: false },
					})
				: null;
		});
	return client;
}
