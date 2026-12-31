"use client";

import { useRouter } from "next/navigation";

import { LoginForm } from "@/components/LoginForm";
import { LanguageSwitch } from "@/components/settings/LanguageSwitch";
import { useSignIn } from "@/lib/api/queries";

export default function LoginPage() {
  const router = useRouter();
  const signIn = useSignIn(() => router.push("/files"));
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 p-4">
      <LoginForm onSubmit={signIn.mutate} busy={signIn.isPending} error={signIn.error?.message} />
      <LanguageSwitch />
    </main>
  );
}
