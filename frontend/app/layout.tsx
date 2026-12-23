import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin", "vietnamese"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Vesto — Vietnam FA × TA Quantitative Intelligence Workstation",
  description:
    "Top-Down Sector Rotation (JdK RRG), VAS Financial Due Diligence (Hybrid RAG + 2-Stage Critic), and Deterministic Cycle/Ichimoku/VSA Engine for the Vietnam Stock Market.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi" className={`${inter.variable} ${jetbrainsMono.variable} dark`}>
      <body className="min-h-screen bg-canvas font-sans text-inkPrimary antialiased selection:bg-brand/30 selection:text-inkPrimary">
        {children}
      </body>
    </html>
  );
}
