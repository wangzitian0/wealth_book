import { useTranslations } from "next-intl";

interface Props {
  base: string;
  /** None: the base currency. */
  chosen?: string;
  /** That have a rate. */
  currencies: string[];
  /** None: back to the base currency, which the address does not name. */
  onChoose: (currency: string | undefined) => void;
}

/** The currency that the reports are read in. The books stay in the base currency. */
export function CurrencyChoice({ base, chosen, currencies, onChoose }: Props) {
  const t = useTranslations("statements");
  const current = chosen ?? base;
  return (
    <label className="flex items-center gap-2 text-sm">
      {t("currency")}
      <select
        value={current}
        onChange={(event) => onChoose(event.target.value === base ? undefined : event.target.value)}
        className="input w-auto py-1"
      >
        {[...new Set([current, ...currencies])].sort().map((each) => (
          <option key={each} value={each}>
            {each}
          </option>
        ))}
      </select>
    </label>
  );
}
