import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import "./globals.css";
import { Session } from "./session";

const archivo = Archivo({
	subsets: ["latin"],
	axes: ["wdth"],
	variable: "--font-archivo",
});

export const metadata: Metadata = { title: "Prumo" };
// Without "cover", env(safe-area-inset-*) is always zero.
export const viewport: Viewport = { viewportFit: "cover" };

export default function RootLayout({
	children,
}: {
	children: React.ReactNode;
}) {
	return (
		<html lang="pt-PT" className={archivo.variable}>
			<body>
				<Session>{children}</Session>
			</body>
		</html>
	);
}
