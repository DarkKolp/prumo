"use client";

import { Icon } from "../icons";
import { useAccount } from "../session";
import ui from "../ui.module.css";
import styles from "./page.module.css";

export default function Profile() {
	const { email, spaces, signOut } = useAccount();
	return (
		<main className={styles.page}>
			<h1>Perfil</h1>
			<section className={styles.account}>
				<div className={styles.who}>
					<p className={ui.mut}>Entraste como</p>
					<p className={styles.email}>{email}</p>
				</div>
				<button
					type="button"
					className={`${ui.btn} ${ui.quiet} ${styles.leave}`}
					onClick={signOut}
				>
					Sair
				</button>
			</section>
			<section className={`${ui.card} ${styles.spaces}`}>
				<div className={ui.title}>
					<h2>Os teus espaços</h2>
				</div>
				<ul className={ui.list}>
					{spaces.map((space) => {
						const shared = space.kind === "shared";
						return (
							<li key={space.id} className={ui.row}>
								<Icon name={shared ? "people" : "lock"} />
								<div className={ui.tx}>
									<b>{space.name}</b>
									<small>
										{shared ? "Outras pessoas também veem" : "Só tu vês"}
									</small>
								</div>
							</li>
						);
					})}
				</ul>
			</section>
		</main>
	);
}
