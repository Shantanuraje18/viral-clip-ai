export default function ProgressBar({ pct }: { pct: number }) {
  const clamped = Math.min(100, Math.max(0, pct));
  return (
    <div className="h-1.5 w-full rounded-full bg-surface-700 overflow-hidden">
      <div
        className="h-full rounded-full bg-brand-500 transition-all duration-700"
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}
