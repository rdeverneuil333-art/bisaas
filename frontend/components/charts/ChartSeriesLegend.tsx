"use client";

type Props = {
  seriesKeys: string[];
  colors: string[];
  className?: string;
};

export function ChartSeriesLegend({ seriesKeys, colors, className = "" }: Props) {
  if (seriesKeys.length <= 1) {
    return null;
  }

  return (
    <div
      className={`flex flex-wrap items-center justify-center gap-x-5 gap-y-1.5 px-3 pb-2 ${className}`}
      aria-hidden
    >
      {seriesKeys.map((key, index) => (
        <div key={key} className="flex items-center gap-1.5">
          <span
            className="h-2.5 w-2.5 shrink-0 rounded-sm"
            style={{ backgroundColor: colors[index % colors.length] }}
          />
          <span className="text-xs text-slate-600 dark:text-slate-400">{key}</span>
        </div>
      ))}
    </div>
  );
}
