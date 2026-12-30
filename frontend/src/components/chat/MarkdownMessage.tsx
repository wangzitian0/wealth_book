// The Markdown of an answer of the assistant: headings, tables, lists, quotes, bold, italic, code and blocks of code. What the model
// writes reaches the page as text of React elements only, so HTML in it is shown as words and never run.

/** **bold**, *italic* and `code` within one line. */
function inline(text: string): React.ReactNode[] {
  // Every second part is what the pattern took.
  return text.split(/(\*\*.*?\*\*|\*.*?\*|`.*?`)/g).map((part, at) => {
    if (at % 2 === 0) return part;
    if (part.startsWith("**")) return <strong key={at}>{part.slice(2, -2)}</strong>;
    if (part.startsWith("`")) {
      return (
        <code key={at} className="rounded border bg-surface px-1 font-mono text-xs">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <em key={at}>{part.slice(1, -1)}</em>;
  });
}

const RULE = /^\s*\|?(\s*:?-+:?\s*\|)+\s*$/; // the line under the head of a table
const BULLET = /^[-*] /;
const NUMBERED = /^\d+\.\s/;

const cells = (line: string) =>
  line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((cell) => cell.trim());

function table(lines: string[], rule: number, key: number) {
  return (
    <div key={key} className="overflow-x-auto rounded-md border">
      <table className="min-w-full divide-y text-left text-xs">
        <thead className="bg-surface-muted">
          <tr>
            {cells(lines[0]).map((cell, at) => (
              <th key={at} className="px-3 py-2 font-medium">
                {inline(cell)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {lines.slice(rule + 1).map((line, row) => (
            <tr key={row}>
              {cells(line).map((cell, at) => (
                <td key={at} className="px-3 py-2 tabular-nums">
                  {inline(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MarkdownMessage({ content }: { content: string }) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let at = 0;

  /** The lines from here on that belong together. */
  function take(belongs: (line: string) => boolean): string[] {
    const from = at;
    while (at < lines.length && belongs(lines[at].trim())) at++;
    return lines.slice(from, at).map((line) => line.trim());
  }

  while (at < lines.length) {
    const line = lines[at].trim();
    const key = blocks.length;
    const heading = /^#{1,3} /.exec(line);
    if (!line) {
      at++;
    } else if (line.startsWith("```")) {
      // As it stands, up to the closing fence; one that is still being written has none yet.
      const from = ++at;
      while (at < lines.length && !lines[at].trim().startsWith("```")) at++;
      blocks.push(
        <pre key={key} className="overflow-x-auto rounded-md border bg-surface p-3 font-mono text-xs">
          <code>{lines.slice(from, at++).join("\n")}</code>
        </pre>,
      );
    } else if (line.startsWith("|") || (line.includes("|") && lines[at + 1]?.includes("---"))) {
      const rows = take((each) => each.includes("|"));
      const rule = rows.findIndex((each) => RULE.test(each));
      // One that is still being written has no rule yet: it shows as it stands.
      blocks.push(
        rule > 0 ? (
          table(rows, rule, key)
        ) : (
          <p key={key} className="whitespace-pre-wrap">
            {inline(rows.join("\n"))}
          </p>
        ),
      );
    } else if (heading) {
      blocks.push(
        <h2 key={key} className={`pt-1 font-semibold ${heading[0].length <= 3 ? "text-base" : ""}`}>
          {inline(line.slice(heading[0].length))}
        </h2>,
      );
      at++;
    } else if (BULLET.test(line)) {
      blocks.push(
        <ul key={key} className="list-disc space-y-1 pl-5">
          {take((each) => BULLET.test(each)).map((each, item) => (
            <li key={item}>{inline(each.replace(BULLET, ""))}</li>
          ))}
        </ul>,
      );
    } else if (NUMBERED.test(line)) {
      blocks.push(
        <ol key={key} start={parseInt(line, 10)} className="list-decimal space-y-1 pl-5">
          {take((each) => NUMBERED.test(each)).map((each, item) => (
            <li key={item}>{inline(each.replace(NUMBERED, ""))}</li>
          ))}
        </ol>,
      );
    } else if (line.startsWith("> ")) {
      blocks.push(
        <blockquote key={key} className="border-l-2 border-accent pl-3 italic text-content-muted">
          {inline(take((each) => each.startsWith("> ")).map((each) => each.slice(2)).join(" "))}
        </blockquote>,
      );
    } else {
      blocks.push(<p key={key}>{inline(line)}</p>);
      at++;
    }
  }
  return <div className="space-y-2">{blocks}</div>;
}
