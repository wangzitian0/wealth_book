// A choice out of a tree as things to tap: the names of the upper levels head their branches, and what is picked is
// marked. Nothing is picked until it is tapped, and a second tap takes the pick back.

export interface PickNode {
  key: string;
  name: string;
  /** A name over its branch, which is not a choice itself. */
  heading?: boolean;
  kids?: PickNode[];
}

interface Props {
  nodes: PickNode[];
  value: string;
  onPick: (key: string) => void;
}

export function PickTree({ nodes, value, onPick }: Props) {
  return (
    <ul className="flex flex-wrap items-start gap-1.5">
      {nodes.map((node) => (
        <li key={node.key} className={node.kids?.length ? "basis-full" : undefined}>
          {node.heading ? (
            <span className="block text-xs font-bold text-content-muted">{node.name}</span>
          ) : (
            <button
              type="button"
              aria-pressed={value === node.key}
              onClick={() => onPick(value === node.key ? "" : node.key)}
              className="chip min-h-11 px-3.5 text-sm"
            >
              {node.name}
              {value === node.key && <span aria-hidden="true"> ✓</span>}
            </button>
          )}
          {node.kids && node.kids.length > 0 && (
            <div className="ml-1 mt-1.5 border-l-2 pl-2.5">
              <PickTree nodes={node.kids} value={value} onPick={onPick} />
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
