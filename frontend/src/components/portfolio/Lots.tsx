// The lots of one security: those that are open, purchase by purchase, and what each sale took.

import type { TradeList } from "@/lib/api/queries";
import { day, money, plain, signed } from "@/lib/format";

interface Props {
  symbol: string;
  lots: TradeList["lots"];
  sold: TradeList["sold"];
}

export function Lots({ symbol, lots, sold }: Props) {
  const name = symbol.toUpperCase();
  const open = lots.filter((of) => of.symbol === name);
  const disposed = sold.filter((of) => of.symbol === name);
  if (open.length === 0 && disposed.length === 0) return null;
  return (
    <details className="text-xs">
      <summary className="cursor-pointer text-accent">Lots of {symbol}</summary>
      {open.length > 0 && (
        <ul aria-label={`Open lots of ${symbol}`} className="mt-1 space-y-1">
          {open.map((of, at) => (
            <li key={at} className="flex justify-between gap-3">
              <span>
                Bought {day(of.day)} · {plain(of.units)} units
              </span>
              <span className="tabular-nums">Cost {money(of.cost, of.currency)}</span>
            </li>
          ))}
        </ul>
      )}
      {disposed.length > 0 && (
        <ul aria-label={`Disposed lots of ${symbol}`} className="mt-2 space-y-1">
          {disposed.map((of, at) => (
            <li key={at} className="flex flex-wrap justify-between gap-x-3">
              <span>
                Sold {day(of.sold)} · {plain(of.units)} units
                {of.acquired !== null && ` · bought ${day(of.acquired)}, held ${of.days} days`}
              </span>
              <span className="tabular-nums">
                {of.cost === null || of.gain === null
                  ? `Proceeds ${money(of.proceeds, of.currency)}, cost not known`
                  : `Cost ${money(of.cost, of.currency)} · proceeds ${money(of.proceeds, of.currency)} · gain ${signed(of.gain, of.currency)}`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
