import styles from "./page.module.css";
import { Session } from "./session";

export default function Home() {
	return (
		<main className={styles.main}>
			<h1>Prumo</h1>
			<Session />
		</main>
	);
}
