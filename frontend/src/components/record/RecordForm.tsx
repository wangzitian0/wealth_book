"use client";

// Record one: money that left or reached an account, as a person remembers it. It is kept as a note, by the one booking
// of notes, and the server says beforehand what that will do with it.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { type ComponentProps, useEffect, useId, useState } from "react";

import { accountLabel } from "@/components/journal/accountLabel";
import { placed } from "@/components/tags/tree";
import { ErrorAlert, Loading } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type Tried, useForeseen, useRecord } from "@/lib/api/pages";
import { useCategories, useFileTargets, useTags } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";

type Way = "out" | "in";

const AMOUNT = new RegExp(`^(${grouped(2)})$`);

/** The value once it has stood still for a moment: what is half typed is not asked about. */
function useStill<Value>(value: Value): Value {
  const [still, setStill] = useState(value);
  const written = JSON.stringify(value);
  useEffect(() => {
    const later = setTimeout(() => setStill(written === undefined ? undefined : JSON.parse(written)), 300);
    return () => clearTimeout(later);
  }, [written]);
  return still;
}

/** A choice with its name beside it, not around it: the name of the field is then the words alone, not its options. */
function Choice({ label, wide, ...select }: ComponentProps<"select"> & { label: string; wide?: boolean }) {
  const id = useId();
  return (
    <div className={`flex min-w-0 flex-col gap-1 text-xs text-content-muted ${wide ? "sm:col-span-2" : ""}`}>
      <label htmlFor={id}>{label}</label>
      <select id={id} className="input py-1 text-sm" {...select} />
    </div>
  );
}

/** What the books would make of it, said before it is saved. */
function Preview({ tried }: { tried: Tried }) {
  const t = useTranslations("pages.record");
  const dates = useDates();
  const { data, error } = useForeseen(tried);
  function text() {
    if (!data) return t("looking");
    const line = data.line && {
      day: dates.day(data.line.day),
      text: data.line.text,
      amount: money(data.line.amount, data.line.currency),
      file: data.line.file_name,
    };
    if (data.outcome === "line" && line) return t("line", line);
    if (data.outcome === "waits") return data.why === "alike" && line ? t("alike", line) : t("covered");
    return t("counted");
  }
  return (
    <section aria-label={t("preview")} className="rounded-md bg-surface-muted p-3 text-sm">
      <p className="font-medium">{t("preview")}</p>
      {error ? <ErrorAlert message={error.message} /> : <p className="mt-1 break-words">{text()}</p>}
    </section>
  );
}

export function RecordForm({ onLeave }: { onLeave?: () => void }) {
  const t = useTranslations("pages.record");
  const names = useNames();
  const accounts = useFileTargets();
  const categories = useCategories();
  const tags = useTags();
  const record = useRecord();
  const [way, setWay] = useState<Way>("out");
  const [day, setDay] = useState(today);
  const [monthOnly, setMonthOnly] = useState(false);
  const [amount, setAmount] = useState("");
  const [account, setAccount] = useState("");
  const [payer, setPayer] = useState("");
  const [payee, setPayee] = useState("");
  const [category, setCategory] = useState("");
  const [labels, setLabels] = useState<Record<string, string>>({});

  const value = ungrouped(amount);
  const whole = day && account && AMOUNT.test(amount) && /[1-9]/.test(value);
  const lines: Tried["lines"] = [
    { account_id: account, direction: way === "out" ? "credit" : "debit", amount: value },
    { account_id: null, direction: way === "out" ? "debit" : "credit", amount: value },
  ];
  const tried = useStill<Tried | undefined>(whole ? { day, month_only: monthOnly, lines } : undefined);

  const failed = accounts.error ?? categories.error ?? tags.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!accounts.data) return <Loading label={t("loading")} />;
  if (accounts.data.length === 0) return <p className="card p-4 text-sm text-content-muted">{t("noAccount")}</p>;

  const offered = (categories.data ?? []).filter((of) => of.side === way || of.side === "either");
  const groups = (tags.data ?? [])
    .filter((of) => of.parent_id === null)
    .map((group) => ({ group, below: placed(tags.data ?? [], group.id) }))
    .filter(({ below }) => below.length > 0);

  function save(event: React.FormEvent) {
    event.preventDefault();
    const memo = [payer, payee].map((each) => each.trim()).filter(Boolean).join(" → ");
    record.mutate(
      {
        // The other side of the money: who was paid, or who paid.
        entry: { day, month_only: monthOnly, memo, lines, draft: false, counterparty: (way === "out" ? payee : payer).trim() || null },
        category: (category || null) as Parameters<typeof record.mutate>[0]["category"],
        labels: Object.entries(labels)
          .filter(([, tag_id]) => tag_id)
          .map(([group_id, tag_id]) => ({ group_id, tag_id })),
      },
      {
        onSuccess: () => {
          setAmount("");
          setPayer("");
          setPayee("");
          setCategory("");
          setLabels({});
        },
      },
    );
  }

  const field = "flex min-w-0 flex-col gap-1 text-xs text-content-muted";
  return (
    <form onSubmit={save} aria-label={t("title")} className="card p-4 text-sm">
      {/* What is typed while a record is on its way would be cleared with it: nothing is typed then. */}
      <fieldset disabled={record.isPending} className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2">
        <fieldset className="flex gap-4 sm:col-span-2">
          <legend className="sr-only">{t("way")}</legend>
          {(["out", "in"] as const).map((of) => (
            <label key={of} className="flex items-center gap-1.5 font-medium">
              <input
                type="radio"
                name="way"
                checked={way === of}
                onChange={() => {
                  setWay(of);
                  setCategory("");
                }}
              />
              {t(of)}
            </label>
          ))}
        </fieldset>
        <div className={field}>
          <label className="flex flex-col gap-1">
            {monthOnly ? t("month") : t("date")}
            {monthOnly ? (
              <input
                type="month"
                required
                className="input py-1 text-sm"
                value={day.slice(0, 7)}
                onChange={(e) => setDay(e.target.value && `${e.target.value}-01`)}
              />
            ) : (
              <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
            )}
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={monthOnly} onChange={(e) => setMonthOnly(e.target.checked)} />
            {t("monthOnly")}
          </label>
        </div>
        <label className={field}>
          {t("amount")}
          <input
            required
            inputMode="decimal"
            pattern={grouped(2)}
            placeholder="0.00"
            className="input py-1 text-right text-sm"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <Choice label={t("account")} wide required value={account} onChange={(e) => setAccount(e.target.value)}>
          <option value="" disabled>
            {t("chooseAccount")}
          </option>
          {accounts.data.map((of) => (
            <option key={of.id} value={of.id}>
              {accountLabel(of)}
            </option>
          ))}
        </Choice>
        {/* The other side is who the record is about; one's own side is the account unless another name is typed. */}
        <label className={field}>
          {t("payer")}
          <input
            required={way === "in"}
            maxLength={200}
            className="input py-1 text-sm"
            placeholder={way === "out" ? (accounts.data.find((of) => of.id === account)?.name ?? "") : ""}
            value={payer}
            onChange={(e) => setPayer(e.target.value)}
          />
        </label>
        <label className={field}>
          {t("payee")}
          <input
            required={way === "out"}
            maxLength={200}
            className="input py-1 text-sm"
            placeholder={way === "in" ? (accounts.data.find((of) => of.id === account)?.name ?? "") : ""}
            value={payee}
            onChange={(e) => setPayee(e.target.value)}
          />
        </label>
        <Choice label={t("category")} wide value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{t("noCategory")}</option>
          {offered.map((of) => (
            <option key={of.code} value={of.code}>
              {names.category(of.code)}
            </option>
          ))}
        </Choice>
        {groups.map(({ group, below }) => (
          <Choice
            key={group.id}
            label={t("labelOf", { group: names.label(group.name) })}
            value={labels[group.id] ?? ""}
            onChange={(e) => setLabels({ ...labels, [group.id]: e.target.value })}
          >
            <option value="">{t("noLabel")}</option>
            {below.map(({ tag, depth }) => (
              <option key={tag.id} value={tag.id}>
                {"\u00a0\u00a0".repeat(depth) + names.label(tag.name)}
              </option>
            ))}
          </Choice>
        ))}
        <div className="space-y-3 sm:col-span-2">
          {tried && whole && <Preview tried={tried} />}
          {record.error && <ErrorAlert message={record.error.message} />}
          <button type="submit" disabled={record.isPending} className="btn-primary w-full py-2 text-sm">
            {record.isPending ? t("saving") : t("save")}
          </button>
          {record.data && (
            <p role="status">
              {t.rich("saved", {
                link: (words) => (
                  <Link href={`/transactions/${record.data.id}`} className="text-accent underline" onClick={onLeave}>
                    {words}
                  </Link>
                ),
              })}
            </p>
          )}
          {record.data?.unsaid && <ErrorAlert message={t("savedOnly", { reason: record.data.unsaid })} />}
        </div>
      </fieldset>
    </form>
  );
}
