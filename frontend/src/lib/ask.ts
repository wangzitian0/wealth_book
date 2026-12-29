// A question about what a page shows, on its way to the chat: it waits there for the person to send it. It does not go
// through the address, where a history or a log would keep what it says of the money.

import { useRouter } from "next/navigation";

const KEY = "question";

/** Open the chat with this question written in it. */
export function useAskAbout() {
  const router = useRouter();
  return (question: string) => {
    sessionStorage.setItem(KEY, question);
    router.push("/chat");
  };
}

export const waitingQuestion = () => sessionStorage.getItem(KEY) ?? "";

export const forgetQuestion = () => sessionStorage.removeItem(KEY);
