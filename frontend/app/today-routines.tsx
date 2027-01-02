import { type CSSProperties, useState } from "react";
import { api, ok } from "../lib/api";
import { Icon } from "./icons";
import styles from "./page.module.css";
import {
	type Act,
	addCount,
	addDays,
	type Day,
	type History,
	hour,
	type Routine,
	weekday,
} from "./today-data";
import { Marks, Tick } from "./today-tasks";
import ui from "./ui.module.css";

const NO_HISTORY = "Não consegui carregar os últimos 7 dias.";
const lastDays = (day: string) =>
	Array.from({ length: 7 }, (_, index) => addDays(day, index - 6));
// A custom property, for a size that comes from the data.
const filled = (value: number) => ({ "--v": value }) as CSSProperties;

function Steps({
	routine,
	startOpen,
	act,
}: {
	routine: Routine;
	startOpen: boolean;
	act: Act;
}) {
	// Kept from the first render: completing a routine does not close it.
	const [open] = useState(startOpen);
	const { name, done, total, complete } = routine;
	return (
		<details className={styles.fold} open={open}>
			<summary>
				<span className={ui.tx}>
					<b>{name}</b>
					<small className={`${styles.sub} ${complete ? styles.ok : ""}`}>
						{complete ? <Icon name="check" /> : null}
						{done} de {total} {total === 1 ? "passo" : "passos"}
						{routine.period === "week" ? " esta semana" : ""}
						{complete ? ", completa" : ""}
						<Marks spaceId={routine.space_id} />
					</small>
				</span>
				<span className={styles.parts} aria-hidden="true">
					{total <= 10 ? (
						routine.tasks.map((task, index) => (
							<i key={task.id} data-on={index < done || undefined} />
						))
					) : (
						// Too many steps for one mark each: one bar.
						<i className={styles.bar} style={filled(done / total)} />
					)}
				</span>
				<Icon name="down" />
			</summary>
			<ul>
				{routine.tasks.map((task) => (
					<li
						key={task.id}
						className={`${ui.row} ${task.done ? styles.done : ""}`}
					>
						<Tick task={task} act={act} />
						<div className={ui.tx}>
							<b>{task.title}</b>
						</div>
						{task.time ? (
							<span className={task.done ? styles.soft : styles.end}>
								{hour(task.time)}
							</span>
						) : null}
					</li>
				))}
			</ul>
		</details>
	);
}

export function Routines({ routines, act }: { routines: Routine[]; act: Act }) {
	if (routines.length === 0) return null;
	const first = routines.find((routine) => !routine.complete);
	return (
		<section className={ui.card} aria-labelledby="routines-title">
			<div className={ui.title}>
				<h2 id="routines-title">Rotinas</h2>
			</div>
			<div className={ui.list}>
				{routines.map((routine) => (
					<Steps
						key={routine.id}
						routine={routine}
						startOpen={routine === first}
						act={act}
					/>
				))}
			</div>
		</section>
	);
}

export function Habits({
	habits,
	day,
	history,
	act,
}: {
	habits: Routine[];
	day: string;
	history: History | "failed" | undefined;
	act: Act;
}) {
	if (habits.length === 0) return null;
	const past = history !== "failed" && history?.day === day ? history : null;

	return (
		<section className={ui.card} aria-labelledby="habits-title">
			<div className={ui.title}>
				<h2 id="habits-title">Hábitos</h2>
				<span className={`${ui.mut} ${styles.aside}`}>últimos 7 dias</span>
			</div>
			<ul>
				{habits.map((habit) => {
					const { id, name, done, total, unit, step, complete } = habit;
					const before = past?.routines.find((one) => one.id === id);
					const week = [...(before?.week ?? []), ...habit.week];
					const values = lastDays(day).map((date) => {
						const count = week.find((one) => one.day === date)?.done ?? 0;
						return { date, value: Math.min(count / total, 1) };
					});
					// "−" takes what there is: the count never goes below zero.
					const count = (asked: number) => {
						const delta = Math.max(asked, -done);
						act(addCount(id, delta), () =>
							ok(
								api.POST("/routines/{routine_id}/count", {
									params: { path: { routine_id: id } },
									body: { day, delta },
								}),
							),
						);
					};
					return (
						<li key={id} className={styles.habit}>
							<div className={ui.tx}>
								<b>{name}</b>
								<small className={`${styles.sub} ${complete ? styles.ok : ""}`}>
									{complete ? <Icon name="check" /> : null}
									{done} de {total} {unit}
									{complete ? ", cumprido" : ""}
									<Marks spaceId={habit.space_id} />
								</small>
							</div>
							<div className={styles.stepper}>
								<button
									type="button"
									aria-label={`Menos ${step}: ${name}`}
									disabled={done === 0}
									onClick={(event) => {
										// At 0 it turns off, and would drop the focus.
										if (done <= step) {
											const plus = event.currentTarget.nextElementSibling;
											(plus as HTMLElement).focus();
										}
										count(-step);
									}}
								>
									<Icon name="minus" />
								</button>
								<button
									type="button"
									className={styles.plus}
									aria-label={`Mais ${step}: ${name}`}
									onClick={() => count(step)}
								>
									<Icon name="plus" />
								</button>
							</div>
							{past ? (
								<div
									className={styles.days}
									role="img"
									aria-label={`${name}: meta cumprida em ${values.filter((one) => one.value === 1).length} dos últimos 7 dias`}
								>
									{values.map(({ date, value }) => (
										<span
											key={date}
											className={date === day ? styles.today : undefined}
										>
											<i style={filled(value)} />
											{weekday(date)[0]}
										</span>
									))}
								</div>
							) : history === "failed" ? null : (
								// Room for the days on their way: nothing jumps when they come.
								<div className={styles.days} />
							)}
						</li>
					);
				})}
			</ul>
			{history === "failed" ? (
				<p role="status" className={ui.mut}>
					{NO_HISTORY}
				</p>
			) : null}
		</section>
	);
}

export function Week({
	data,
	history,
}: {
	data: Day;
	history: History | "failed" | undefined;
}) {
	const title = (
		<div className={ui.title}>
			<h2 id="week-title">Últimos 7 dias</h2>
		</div>
	);
	if (history === "failed") {
		return (
			<section className={ui.card} aria-labelledby="week-title">
				{title}
				<p role="status" className={ui.mut}>
					{NO_HISTORY}
				</p>
			</section>
		);
	}
	if (history?.day !== data.day) return null;

	const todayDone = data.tasks.filter((task) => task.done).length;
	const days = lastDays(data.day).map((date) => ({
		date,
		done:
			date === data.day
				? todayDone
				: history.done.filter((task) => task.day === date).length,
	}));
	const sum = days.reduce((total, one) => total + one.done, 0);
	const left = data.tasks.length - todayDone;
	if (sum === 0 && left === 0) return null;
	const top = Math.max(data.tasks.length, ...days.map((one) => one.done));
	const label = days
		.map(({ date, done }) =>
			date === data.day
				? `hoje ${done} de ${data.tasks.length}`
				: `${weekday(date)} ${done}`,
		)
		.join(", ");

	return (
		<section className={ui.card} aria-labelledby="week-title">
			<div className={ui.title}>
				<h2 id="week-title">Últimos 7 dias</h2>
				<span className={`${ui.mut} ${styles.aside}`}>
					{sum === 1 ? "1 tarefa feita" : `${sum} tarefas feitas`}
				</span>
			</div>
			<div
				className={styles.cols}
				role="img"
				aria-label={`Tarefas feitas por dia: ${label}`}
			>
				{days.map(({ date, done }) => {
					const today = date === data.day;
					return (
						<span key={date} className={today ? styles.today : undefined}>
							<b>
								{today && data.tasks.length > 0
									? `${done}/${data.tasks.length}`
									: done}
							</b>
							{today && left > 0 ? (
								<i className={styles.left} style={filled(left / top)} />
							) : null}
							<i style={filled(done / top)} />
							{today ? "hoje" : weekday(date).slice(0, 3)}
						</span>
					);
				})}
			</div>
		</section>
	);
}
