"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

interface Props {
  onSubmit: (values: { email: string; password: string; displayName?: string; create: boolean }) => void;
  busy: boolean;
  error?: string;
}

export function LoginForm({ onSubmit, busy, error }: Props) {
  const t = useTranslations("app.login");
  const [create, setCreate] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  return (
    <form
      className="card w-full max-w-sm space-y-4 p-6"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit({ email, password, displayName: create ? name : undefined, create });
      }}
    >
      <div>
        <h1 className="text-2xl font-semibold">wealth_book</h1>
        <p className="mt-1 text-sm text-content-muted">
          {create ? t("createIntro") : t("signInIntro")}
        </p>
      </div>
      {create && (
        <label className="block text-sm font-medium">
          {t("name")}
          <input
            type="text"
            maxLength={40}
            autoComplete="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="input mt-1 block w-full font-normal"
          />
        </label>
      )}
      <label className="block text-sm font-medium">
        {t("email")}
        <input
          type="email"
          required
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="input mt-1 block w-full font-normal"
        />
      </label>
      <label className="block text-sm font-medium">
        {t("password")}
        <input
          type="password"
          required
          minLength={create ? 8 : undefined}
          autoComplete={create ? "new-password" : "current-password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="input mt-1 block w-full font-normal"
        />
        {create && <span className="mt-1 block text-xs font-normal text-content-muted">{t("atLeast")}</span>}
      </label>
      {error && (
        <p role="alert" className="alert-error">
          {error}
        </p>
      )}
      <button type="submit" disabled={busy} className="btn-primary w-full">
        {create ? t("create") : t("signIn")}
      </button>
      <button type="button" onClick={() => setCreate(!create)} className="w-full text-sm text-accent hover:underline">
        {create ? t("haveAccount") : t("newHere")}
      </button>
    </form>
  );
}
