import React from "react";

export function PageContainer({
  children,
  size = "regular",
}: {
  children: React.ReactNode;
  size?: "regular" | "narrow" | "wide";
}) {
  return <main className={`page-container ${size}`}>{children}</main>;
}
