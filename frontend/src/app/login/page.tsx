"use client";

import { useRouter } from "next/navigation";

import { LoginForm } from "@/components/LoginForm";
import { useSignIn } from "@/lib/api/queries";

export default function LoginPage() {
  const router = useRouter();
  const signIn = useSignIn(() => router.push("/files"));
  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <LoginForm onSubmit={signIn.mutate} busy={signIn.isPending} error={signIn.error?.message} />
    </main>
  );
}
