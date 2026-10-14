export function ErrorState({ title, body }: { title: string; body: string }) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-3 rounded-lg border border-red-200 bg-red-50 px-6 py-10"
    >
      <p className="text-sm font-medium text-red-900">{title}</p>
      <p className="max-w-xl text-sm text-red-700">{body}</p>
    </div>
  );
}
