"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { AdvisorBrief } from "@/components/books/AdvisorBrief";
import { Composer } from "@/components/chat/Composer";
import { Messages } from "@/components/chat/Messages";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  useAsk,
  useBrief,
  useConversation,
  useConversations,
  useDeleteConversation,
} from "@/lib/api/queries";
import { forgetQuestion, waitingQuestion } from "@/lib/ask";
import { today } from "@/lib/period";
import { useSpan } from "@/components/statements/Frame";
import { monthsHeld, yearToSpeakOf } from "@/lib/coverage";

// Kept in the browser once the person has read what the chat sends out.
const NOTICE_READ = "chat-notice";

// Ways in for an empty conversation.
const SUGGESTIONS = ["spending", "netWorth", "grew", "uncategorized", "unusual"] as const;

export default function ChatPage() {
  const t = useTranslations("wealth.chat");
  // Not chosen yet: the newest conversation is open. `null`: a new one.
  const [chosen, setChosen] = useState<string | null>();
  // A question that another page asked waits here. This page is built in the browser only, after the sign-in.
  const [arrived] = useState(waitingQuestion);
  const [draft, setDraft] = useState(arrived);
  // It is forgotten at once, so that a reload does not send it again.
  useEffect(forgetQuestion, []);
  const [noticed, setNoticed] = useState(() => localStorage.getItem(NOTICE_READ) !== null);
  const conversations = useConversations();
  const brief = useBrief(today());
  // The first bubble says what the answers can rest on: the months that all files cover, of the latest year with data.
  const { span, held, ready } = useSpan("/");
  const year = yearToSpeakOf(held, span.end);
  const open = chosen === undefined ? (conversations.data?.[0]?.id ?? null) : chosen;
  const kept = useConversation(open);
  const asking = useAsk(setChosen);
  const remove = useDeleteConversation(() => setChosen(null));
  const error = conversations.error ?? kept.error ?? asking.error ?? remove.error;

  const messages = [...((open && kept.data) || [])];
  if (asking.isPending) {
    messages.push(
      { id: "", role: "user", content: asking.variables.message, created_at: "", links: [], proposals: [], cards: [] },
      { id: "", role: "assistant", content: asking.reply, created_at: "", links: [], proposals: [], cards: [] },
    );
  }

  /** Another conversation: what went wrong in the last one is not said there. */
  function show(session: string | null) {
    asking.reset();
    setChosen(session);
  }

  const busy = asking.isPending || !conversations.data;

  function send(question: string) {
    const message = question.trim();
    // A question that got no answer comes back to where it was written, unless the next one is being written there.
    asking.mutate({ message, session: open }, { onError: () => setDraft((written) => written || message) });
    // What else is being written in the box stays there.
    setDraft((written) => (written.trim() === message ? "" : written));
  }

  // The question that arrived is sent once, when it is known which conversation is open.
  const sent = useRef(false);
  useEffect(() => {
    if (!arrived || !conversations.data || sent.current) return;
    sent.current = true;
    send(arrived);
  });

  function confirmDelete(session: string) {
    if (window.confirm(t("confirmDelete"))) remove.mutate(session);
  }

  const asked = new Set(messages.filter((of) => of.role === "user").map((of) => of.content));

  return (
    <div className="flex min-h-[calc(100dvh-9rem)] flex-col gap-3">
      <PageHeader title={t("title")} description={t("description")} aside={t("aside")} />
      {conversations.data && conversations.data.length > 0 && (
        <div className="flex gap-2">
          <select
            aria-label={t("conversation")}
            className="input min-w-0 flex-1 text-sm"
            value={open ?? ""}
            disabled={asking.isPending}
            onChange={(event) => show(event.target.value || null)}
          >
            <option value="">{t("newConversation")}</option>
            {conversations.data.map((of) => (
              <option key={of.id} value={of.id}>
                {of.title}
              </option>
            ))}
          </select>
          {open && (
            <button
              type="button"
              className="btn-danger text-sm"
              disabled={asking.isPending || remove.isPending}
              onClick={() => confirmDelete(open)}
            >
              {t("delete")}
            </button>
          )}
        </div>
      )}
      {!conversations.data && !conversations.error && <Loading label={t("loading")} />}
      {ready && (
        <p className="max-w-[90%] self-start rounded-2xl rounded-bl-sm border bg-surface-card px-3.5 py-2.5 text-sm">
          {t("first", { year, full: monthsHeld(held, year).filter((state) => state === "full").length })}
        </p>
      )}
      {messages.length > 0 && <Messages messages={messages} />}
      {messages.length === 0 && brief && <AdvisorBrief books={brief} onAsk={send} disabled={busy} />}
      {error && <ErrorAlert message={error.message} />}
      {!noticed && (
        <section aria-label={t("disclaimer")} className="card flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
          <p className="min-w-0 flex-1 basis-60 text-content-muted">{t("notice")}</p>
          <button
            type="button"
            className="btn-primary py-1 text-xs"
            onClick={() => {
              localStorage.setItem(NOTICE_READ, "read");
              setNoticed(true);
            }}
          >
            {t("understood")}
          </button>
        </section>
      )}
      {/* The suggestions and the box stay at the bottom, above the bar of a phone. */}
      <div className="sticky bottom-[calc(var(--bar-clear)-10px)] z-[1] -mx-1 mt-auto space-y-2 bg-surface px-1 pb-3 pt-1.5 md:bottom-0 md:pb-2">
        {!draft && (
        <ul aria-label={t("suggestions")} className="flex gap-1.5 overflow-x-auto md:flex-wrap">
          {SUGGESTIONS.map((suggestion) => {
            const question = t(`suggestion.${suggestion}`);
            if (asked.has(question)) return null;
            return (
              <li key={suggestion} className="shrink-0">
                <button type="button" className="chip text-left" disabled={busy} onClick={() => send(question)}>
                  {question}
                </button>
              </li>
            );
          })}
        </ul>
        )}
        <Composer value={draft} onChange={setDraft} onAsk={() => send(draft)} disabled={busy} />
      </div>
    </div>
  );
}
