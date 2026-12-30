import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { get } from "./api";

let client: Promise<SupabaseClient | null> | undefined;

// null: the API has no Supabase values. A failure stays until the page reloads.
export function getSupabase() {
	client ??= get("/config").then((config) =>
		config.supabase_url && config.supabase_publishable_key
			? createClient(config.supabase_url, config.supabase_publishable_key, {
					auth: { detectSessionInUrl: false },
				})
			: null,
	);
	return client;
}
