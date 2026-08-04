import Link from "next/link";
import React from "react";

type ButtonProps = {
  children: React.ReactNode;
  type?: "button" | "submit" | "reset";
  disabled?: boolean;
  onClick?: () => void;
};

type LinkButtonProps = {
  children: React.ReactNode;
  href: string;
};

export function PrimaryButton({
  children,
  type = "button",
  disabled = false,
  onClick,
}: ButtonProps) {
  return (
    <button
      className="button primary"
      disabled={disabled}
      onClick={onClick}
      type={type}
    >
      {children}
    </button>
  );
}

export function PrimaryLinkButton({ children, href }: LinkButtonProps) {
  return (
    <Link className="button primary link-button" href={href}>
      {children}
    </Link>
  );
}

export function SecondaryButton({
  children,
  type = "button",
  disabled = false,
  onClick,
}: ButtonProps) {
  return (
    <button
      className="button secondary"
      disabled={disabled}
      onClick={onClick}
      type={type}
    >
      {children}
    </button>
  );
}

export function SecondaryLinkButton({ children, href }: LinkButtonProps) {
  return (
    <Link className="button secondary link-button" href={href}>
      {children}
    </Link>
  );
}
