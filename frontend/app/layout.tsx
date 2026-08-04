import type { Metadata } from "next";
import { AppHeader } from "@/components/ui/AppHeader";
import "./globals.css";

export const metadata: Metadata = {
  title: "ForgettingCurve V2",
  description: "Local forgetting-curve research foundation.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>
        <AppHeader />
        {children}
      </body>
    </html>
  );
}
