import { useTranslations } from "next-intl";

import { useServerWords } from "@/lib/server-words";

// The reasons that reach a page as an English sentence, from the server or from the client of it.
const KNOWN = {
  "Invalid email or password": "credentials",
  "An account with this email already exists": "exists",
  "Registration is closed": "closed",
  "The answer broke off. Ask again.": "brokeOff",
  "A file is at most 10 MB": "tooLarge",
} as const;

/** A reason that a request failed, in the language of the page where the page knows it. */
export function useSaid() {
  const t = useTranslations("app.errors");
  const { said } = useServerWords();
  return (message: string) => (message in KNOWN ? t(KNOWN[message as keyof typeof KNOWN]) : said(message));
}
