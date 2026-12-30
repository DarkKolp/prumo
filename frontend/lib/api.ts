import type { paths } from "./api-types";

// The GET endpoints that have no path parameters.
type GetPath = {
	[P in keyof paths]: paths[P] extends { get: unknown }
		? P extends `${string}{${string}`
			? never
			: P
		: never;
}[keyof paths];

type Answer<P extends GetPath> = paths[P]["get"] extends {
	responses: { 200: { content: { "application/json": infer Body } } };
}
	? Body
	: never;

export class ApiError extends Error {
	constructor(
		readonly status: number,
		readonly detail?: string,
	) {
		super(detail ?? `API answered ${status}`);
	}
}

export async function get<P extends GetPath>(
	path: P,
	token?: string,
): Promise<Answer<P>> {
	const response = await fetch(`/api${path}`, {
		headers: token ? { authorization: `Bearer ${token}` } : {},
	});
	if (!response.ok) {
		const body = await response.json().catch(() => null);
		throw new ApiError(
			response.status,
			typeof body?.detail === "string" ? body.detail : undefined,
		);
	}
	return response.json();
}
