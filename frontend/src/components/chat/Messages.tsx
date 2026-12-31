"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import type { Message } from "@/lib/api/queries";

import { useLinkLabel } from "./linkLabel";
import { MarkdownMessage } from "./MarkdownMessage";
import { ProposalCard } from "./ProposalCard";

/** What was asked and answered, the oldest first; the newest is kept in view. */
export function Messages({ messages }: { messages: Message[] }) {
  const t = useTranslations("wealth.chat");
  const labelOf = useLinkLabel();
  const end = useRef<HTMLDivElement>(null);
  const said = messages.at(-1)?.content;
  const proposed = messages.at(-1)?.proposals.length; // they come after the words, with the conversation read again
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" }); // a browser can give a promise back: an effect must not
  }, [said, proposed]);
  return (
    <>
      <ol aria-label={t("messages")} className="space-y-3">
        {messages.map((message, index) => (
          <li
            key={index}
            aria-label={message.role === "user" ? t("you") : t("assistant")}
            className={`w-fit max-w-[90%] break-words rounded-2xl px-3.5 py-2.5 text-sm ${
              message.role === "user" ? "ml-auto whitespace-pre-wrap !rounded-br bg-accent text-content-inverse" : "card !rounded-bl"
            }`}
          >
            {message.role === "user" ? (
              message.content
            ) : message.content ? (
              <MarkdownMessage content={message.content} />
            ) : (
              t("reading")
            )}
            {/* By when it was said: a card of another conversation does not take over what was chosen on this one. */}
            {message.proposals.map((proposal, at) => (
              <ProposalCard key={`${message.id} ${at}`} of={proposal} messageId={message.id} number={at} />
            ))}
            {message.links.length > 0 && (
              <nav aria-label={t("behind")} className="mt-3 flex flex-wrap gap-2">
                {message.links.map((link) => (
                  <Link key={link.href} href={link.href} className="btn-secondary text-xs">
                    {labelOf(link)}
                  </Link>
                ))}
              </nav>
            )}
          </li>
        ))}
      </ol>
      <div ref={end} />
    </>
  );
}
