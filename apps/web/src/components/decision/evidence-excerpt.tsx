export function EvidenceExcerpt({ quote }: { quote: string }) {
  return (
    <p className="flex gap-1.5 text-xs text-slate-500">
      <span aria-hidden className="text-slate-400">
        &ldquo;
      </span>
      <span className="italic">{quote}</span>
      <span aria-hidden className="text-slate-400">
        &rdquo;
      </span>
    </p>
  );
}
