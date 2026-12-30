"use client";

import { useEffect, useState } from "react";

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

// Kept in the browser once the person has read what the chat sends out.
const NOTICE_READ = "chat-notice";

// Ways in for an empty conversation.
const SUGGESTIONS = [
  "What are my expenses this month?",
  "What is my current net worth?",
  "Which categories grew the most this month?",
  "What money still has no category?",
  "Any unusual spending trends?",
];

export default function ChatPage() {
  // Not chosen yet: the newest conversation is open. `null`: a new one.
  const [chosen, setChosen] = useState<string | null>();
  // A question that another page wrote waits here. This page is built in the browser only, after the sign-in.
  const [draft, setDraft] = useState(waitingQuestion);
  useEffect(forgetQuestion, []);
  const [noticed, setNoticed] = useState(() => localStorage.getItem(NOTICE_READ) !== null);
  const conversations = useConversations();
  const brief = useBrief(today());
  const open = chosen === undefined ? (conversations.data?.[0]?.id ?? null) : chosen;
  const kept = useConversation(open);
  const asking = useAsk(setChosen);
  const remove = useDeleteConversation(() => setChosen(null));
  const error = conversations.error ?? kept.error ?? asking.error ?? remove.error;

  const messages = [...((open && kept.data) || [])];
  if (asking.isPending) {
    messages.push(
      { role: "user", content: asking.variables.message, created_at: "", links: [] },
      { role: "assistant", content: asking.reply, created_at: "", links: [] },
    );
  }

  /** Another conversation: what went wrong in the last one is not said there. */
  function show(session: string | null) {
    asking.reset();
    setChosen(session);
  }

  function send() {
    const message = draft.trim();
    // A question that got no answer comes back to where it was written, unless the next one is being written there.
    asking.mutate({ message, session: open }, { onError: () => setDraft((written) => written || message) });
    setDraft("");
  }

  function confirmDelete(session: string) {
    if (window.confirm("Delete this conversation? Its questions and answers are gone.")) remove.mutate(session);
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Chat" description="Ask about your money. The assistant reads your books and changes nothing." />
      {conversations.data && conversations.data.length > 0 && (
        <div className="flex gap-2">
          <select
            aria-label="Conversation"
            className="input min-w-0 flex-1 text-sm"
            value={open ?? ""}
            disabled={asking.isPending}
            onChange={(event) => show(event.target.value || null)}
          >
            <option value="">New conversation</option>
            {conversations.data.map((of) => (
              <option key={of.id} value={of.id}>
                {of.title}
              </option>
            ))}
          </select>
          {open && (
            <button
              type="button"
              className="btn-secondary text-sm"
              disabled={asking.isPending || remove.isPending}
              onClick={() => confirmDelete(open)}
            >
              Delete
            </button>
          )}
        </div>
      )}
      {!conversations.data && !conversations.error && <Loading label="Loading the conversations" />}
      {messages.length > 0 && <Messages messages={messages} />}
      {messages.length === 0 && !draft && (
        <ul aria-label="Questions to start with" className="flex flex-wrap gap-2">
          {SUGGESTIONS.map((suggestion) => (
            <li key={suggestion}>
              <button type="button" className="btn-secondary text-left text-sm" onClick={() => setDraft(suggestion)}>
                {suggestion}
              </button>
            </li>
          ))}
        </ul>
      )}
      {messages.length === 0 && brief && <AdvisorBrief books={brief} onAsk={setDraft} />}
      {error && <ErrorAlert message={error.message} />}
      <Composer value={draft} onChange={setDraft} onAsk={send} disabled={asking.isPending || !conversations.data} />
      {!noticed && (
        <section aria-label="Disclaimer" className="card flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
          <p className="min-w-0 flex-1 basis-60 text-content-muted">
            What you ask, and what the assistant reads of your books to answer, is sent to the AI model provider. An
            answer can be wrong, and it is not professional financial advice.
          </p>
          <button
            type="button"
            className="btn-primary py-1 text-xs"
            onClick={() => {
              localStorage.setItem(NOTICE_READ, "read");
              setNoticed(true);
            }}
          >
            I understand
          </button>
        </section>
      )}
    </div>
  );
}
