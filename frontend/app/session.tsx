"use client";

import {
	isAuthRetryableFetchError,
	type SupabaseClient,
} from "@supabase/supabase-js";
import {
	type Dispatch,
	type FormEvent,
	type SetStateAction,
	useEffect,
	useState,
} from "react";
import { ApiError, get } from "../lib/api";
import type { components } from "../lib/api-types";
import { getSupabase } from "../lib/auth";
import styles from "./page.module.css";

type View =
	| { name: "loading" }
	| { name: "form"; error?: string; sending?: boolean }
	| { name: "spaces"; spaces: components["schemas"]["SpaceOut"][] }
	| { name: "unreachable" }
	| { name: "unconfigured" };

const ENDED: View = {
	name: "form",
	error: "A sessão acabou. Entra outra vez.",
};

async function load(
	supabase: SupabaseClient,
	setView: Dispatch<SetStateAction<View>>,
) {
	// This load's own view: once anything replaces it, the answer is too late.
	const mine: View = { name: "loading" };
	setView(mine);
	const show = (next: View) => setView((view) => (view === mine ? next : view));
	let token: string | undefined;
	try {
		const { data, error } = await supabase.auth.getSession();
		if (error) {
			show(isAuthRetryableFetchError(error) ? { name: "unreachable" } : ENDED);
		} else if (!data.session) {
			show({ name: "form" });
		} else {
			token = data.session.access_token;
			const spaces = await get("/spaces", token);
			show({ name: "spaces", spaces });
		}
	} catch (error) {
		if (error instanceof ApiError && error.status === 401) {
			show(ENDED);
			// Someone may have signed in since: only the refused session ends.
			const { data } = await supabase.auth.getSession();
			if (data.session?.access_token === token) {
				await supabase.auth.signOut({ scope: "local" });
			}
		} else {
			show({ name: "unreachable" });
		}
	}
}

export function Session() {
	const [view, setView] = useState<View>({ name: "loading" });

	useEffect(() => {
		let mounted = true;
		let unsubscribe: (() => void) | undefined;
		getSupabase().then(
			(supabase) => {
				if (!mounted) return;
				if (!supabase) {
					setView({ name: "unconfigured" });
					return;
				}
				// Subscribed before the stored session is read, so a refused refresh
				// is heard. A form already on screen stays as it is.
				const { data } = supabase.auth.onAuthStateChange((event) => {
					if (event === "SIGNED_OUT") {
						setView((view) => (view.name === "form" ? view : ENDED));
					}
				});
				unsubscribe = () => data.subscription.unsubscribe();
				load(supabase, setView);
			},
			() => {
				if (mounted) setView({ name: "unreachable" });
			},
		);
		return () => {
			mounted = false;
			unsubscribe?.();
		};
	}, []);

	async function signIn(event: FormEvent<HTMLFormElement>) {
		event.preventDefault();
		const fields = new FormData(event.currentTarget);
		setView({ name: "form", sending: true });
		const supabase = await getSupabase();
		if (!supabase) return;
		const { error } = await supabase.auth
			.signInWithPassword({
				email: String(fields.get("email")),
				password: String(fields.get("password")),
			})
			.catch((thrown) => ({ error: thrown }));
		if (error) {
			setView({
				name: "form",
				error:
					error.code === "invalid_credentials"
						? "Email ou password errados."
						: "Não consegui entrar. Tenta outra vez.",
			});
			return;
		}
		await load(supabase, setView);
	}

	async function signOut() {
		// The form goes up first, so SIGNED_OUT does not call this an ended session.
		// Disabled meanwhile: removing the session can take a while.
		setView({ name: "form", sending: true });
		try {
			const supabase = await getSupabase();
			await supabase?.auth.signOut({ scope: "local" });
		} finally {
			setView({ name: "form" });
		}
	}

	switch (view.name) {
		case "loading":
			return <p role="status">A carregar…</p>;
		case "unconfigured":
			return (
				<p role="alert" className={styles.error}>
					O login não está configurado na API.
				</p>
			);
		case "unreachable":
			return (
				<>
					<p role="alert" className={styles.error}>
						Não consegui ligar ao Prumo.
					</p>
					{/* A reload, because supabase-js keeps a failed refresh for 60 s. */}
					<button type="button" onClick={() => window.location.reload()}>
						Tentar outra vez
					</button>
				</>
			);
		case "form":
			return (
				<form className={styles.form} onSubmit={signIn}>
					{view.error ? (
						<p role="alert" className={styles.error}>
							{view.error}
						</p>
					) : null}
					<label>
						Email
						<input name="email" type="email" autoComplete="email" required />
					</label>
					<label>
						Password
						<input
							name="password"
							type="password"
							autoComplete="current-password"
							required
						/>
					</label>
					<button type="submit" disabled={view.sending}>
						Entrar
					</button>
				</form>
			);
		case "spaces":
			return (
				<>
					<h2>Os teus espaços</h2>
					<ul className={styles.spaces}>
						{view.spaces.map((space) => (
							<li key={space.id}>{space.name}</li>
						))}
					</ul>
					<button type="button" className={styles.quiet} onClick={signOut}>
						Sair
					</button>
				</>
			);
	}
}
