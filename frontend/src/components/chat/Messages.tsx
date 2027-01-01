"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useRef } from "react";

import type { Message } from "@/lib/api/queries";

import { AnswerCard } from "./AnswerCard";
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
  const shown = messages.at(-1)?.cards.length; // and so do the cards and the pages behind
  const behind = messages.at(-1)?.links.length;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" }); // a browser can give a promise back: an effect must not
  }, [said, proposed, shown, behind]);
  return (
    <>
      <ol aria-label={t("messages")} className="space-y-3">
        {messages.map((message, index) =>
          message.role === "user" ? (
            <li
              key={index}
              aria-label={t("you")}
              className="ml-auto w-fit max-w-[90%] whitespace-pre-wrap break-words rounded-2xl rounded-br bg-accent px-3.5 py-2.5 text-sm text-content-inverse"
            >
              {message.content}
            </li>
          ) : (
            // The words, and under them what they are about: each figure, change or gap on a card of its own.
            <li key={index} aria-label={t("assistant")} className="flex max-w-[95%] flex-col gap-2 break-words text-sm md:max-w-xl">
              <div className="card w-fit max-w-full !rounded-bl px-3.5 py-2.5">
                {message.content ? <MarkdownMessage content={message.content} /> : t("reading")}
              </div>
              {message.cards.map((card, at) => (
                <AnswerCard key={at} of={card} />
              ))}
              {/* By when it was said: a card of another conversation does not take over what was chosen on this one. */}
              {message.proposals.map((proposal, at) => (
                <ProposalCard key={`${message.id} ${at}`} of={proposal} messageId={message.id} number={at} />
              ))}
              {message.links.length > 0 && (
                <nav aria-label={t("behind")} className="flex flex-wrap gap-2">
                  {message.links.map((link) => (
                    <Link key={link.href} href={link.href} className="btn-secondary text-xs">
                      {labelOf(link)}
                    </Link>
                  ))}
                </nav>
              )}
            </li>
          ),
        )}
      </ol>
      {/* The box of the question stands over the foot of the page. */}
      <div ref={end} className="scroll-mb-56 md:scroll-mb-36" />
    </>
  );
}
