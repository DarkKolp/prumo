import type { NextConfig } from "next";
import {
	PHASE_PRODUCTION_BUILD,
	PHASE_PRODUCTION_SERVER,
} from "next/constants";

const nextConfig: NextConfig = {
	agentRules: false,
	experimental: { agentUpgrade: false },
	// Until "Hoje" takes "/". Temporary: browsers keep a permanent redirect.
	redirects: async () => [
		{ source: "/", destination: "/perfil", permanent: false },
	],
};

export default function config(phase: string): NextConfig {
	// `next typegen` loads the config in the build phase, but never calls the API.
	if (
		(phase === PHASE_PRODUCTION_BUILD || phase === PHASE_PRODUCTION_SERVER) &&
		!process.argv.includes("typegen") &&
		!/^https?:$/.test(URL.parse(process.env.API_URL ?? "")?.protocol ?? "")
	) {
		throw new Error(
			"API_URL must be the http(s) address of the API, for example https://api.example.com",
		);
	}
	return nextConfig;
}
