import { useSaid } from "@/lib/said";

export function PageHeader({ title, description }: { title: string; description?: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {description && <p className="mt-1 text-sm text-content-muted">{description}</p>}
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
