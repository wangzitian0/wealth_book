"use client";

import { useEffect, useRef } from "react";

/** What was asked and answered, the oldest first; the newest is kept in view. */
export function Messages({ messages }: { messages: { role: "user" | "assistant"; content: string }[] }) {
  const end = useRef<HTMLDivElement>(null);
  const said = messages.at(-1)?.content;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" }); // a browser can give a promise back: an effect must not
  }, [said]);
  return (
    <>
      <ol aria-label="Messages" className="space-y-3">
        {messages.map((message, index) => (
          <li
            key={index}
            aria-label={message.role === "user" ? "You" : "Assistant"}
            className={`w-fit max-w-[90%] whitespace-pre-wrap break-words rounded-lg px-4 py-3 text-sm ${
              message.role === "user" ? "ml-auto bg-accent-muted" : "card"
            }`}
          >
            {message.content || "Reading your books…"}
          </li>
        ))}
      </ol>
      <div ref={end} />
    </>
  );
}
