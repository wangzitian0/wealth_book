import { useSaid } from "@/lib/said";

export function PageHeader({ title, description }: { title: string; description?: string }) {
  return (
    <div className="mb-3">
      {/* On a phone with no period above, the bell stands at the end of this row. */}
      <h1 className="flex min-h-11 items-center text-xl font-bold max-md:pr-12">{title}</h1>
      {description && <p className="text-xs text-content-muted">{description}</p>}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="card p-8 text-center text-sm text-content-muted">
      {label}…
    </p>
  );
}

export function ErrorAlert({ message }: { message: string }) {
  const said = useSaid();
  return (
    <p role="alert" className="alert-error">
      {said(message)}
    </p>
  );
}
