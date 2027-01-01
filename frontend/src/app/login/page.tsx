"use client";

import { useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";

import { LoginForm } from "@/components/LoginForm";
import { LanguageSwitch } from "@/components/settings/LanguageSwitch";
import { useSignIn } from "@/lib/api/queries";

const never = () => () => undefined;

export default function LoginPage() {
  const router = useRouter();
  const signIn = useSignIn(() => router.push("/files"));
  // The server sends this page before the browser can answer it: a click would be lost, and a typed email wiped when
  // the script takes over. So nothing on it can be used until then.
  const ready = useSyncExternalStore(never, () => true, () => false);
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 p-4">
      <fieldset disabled={!ready} className="flex w-full flex-col items-center gap-4">
        <LoginForm onSubmit={signIn.mutate} busy={signIn.isPending} error={signIn.error?.message} />
        <LanguageSwitch />
      </fieldset>
    </main>
  );
}
