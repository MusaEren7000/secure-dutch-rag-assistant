import type { Metadata } from "next";

import { AppShell } from "@/components/AppShell";
import { AuthProvider } from "@/context/AuthContext";
import { SessionHistoryProvider } from "@/context/SessionHistoryContext";
import { ThemeProvider } from "@/context/ThemeContext";
import "./globals.css";

export const metadata: Metadata = {
  title: "Van der Berg & De Vries — Kennisassistent (DEMO)",
  description:
    "Beveiligde Nederlandse kennisassistent met rolgebaseerde toegang en bronverwijzingen.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="nl" suppressHydrationWarning>
      <body className="min-h-screen antialiased">
        <ThemeProvider>
          <AuthProvider>
            <SessionHistoryProvider>
              <AppShell>{children}</AppShell>
            </SessionHistoryProvider>
          </AuthProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
