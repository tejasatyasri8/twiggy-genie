import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Twiggy Genie — Safe Conversational Food Ordering",
  description:
    "Order food effortlessly with diet, allergen, and budget guardrails enforced at every step.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="min-h-screen font-sans antialiased bg-[var(--bg)] text-[var(--ink)]">
        {children}
      </body>
    </html>
  );
}
