import type { ChangeEvent, ReactNode } from "react";

export function matchesQuery(query: string, values: (string | number | null | undefined)[]): boolean {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return true;
  return terms.every((term) =>
    values.some((value) => String(value ?? "").toLowerCase().includes(term)),
  );
}

export function inDateRange(date: string | null | undefined, from: string, to: string): boolean {
  const day = (date ?? "").slice(0, 10);
  if (from && (!day || day < from)) return false;
  if (to && (!day || day > to)) return false;
  return true;
}

export function SearchInput({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <input
      value={value}
      onChange={(event: ChangeEvent<HTMLInputElement>) => onChange(event.target.value)}
      placeholder={placeholder}
      className="h-10 w-full min-w-0 max-w-sm border border-[#bcc7c1] bg-white px-3"
    />
  );
}

export function SelectFilter({
  value,
  onChange,
  label,
  options,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  options: [string, string][];
}) {
  return (
    <label className="text-xs font-bold text-[#617068]">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="ml-2 h-10 border border-[#bcc7c1] bg-white px-2 text-sm font-normal text-[#17362b]"
      >
        {options.map(([optionValue, optionLabel]) => (
          <option key={optionValue} value={optionValue}>
            {optionLabel}
          </option>
        ))}
      </select>
    </label>
  );
}

export function DateRangeFilter({
  from,
  to,
  onFrom,
  onTo,
}: {
  from: string;
  to: string;
  onFrom: (value: string) => void;
  onTo: (value: string) => void;
}) {
  return (
    <>
      <label className="text-xs font-bold text-[#617068]">
        From
        <input
          type="date"
          value={from}
          onChange={(event) => onFrom(event.target.value)}
          className="ml-2 h-10 border border-[#bcc7c1] bg-white px-2 text-sm font-normal text-[#17362b]"
        />
      </label>
      <label className="text-xs font-bold text-[#617068]">
        To
        <input
          type="date"
          value={to}
          onChange={(event) => onTo(event.target.value)}
          className="ml-2 h-10 border border-[#bcc7c1] bg-white px-2 text-sm font-normal text-[#17362b]"
        />
      </label>
    </>
  );
}

export function FilterBar({
  children,
  shown,
  total,
  onReset,
  hasFilters,
}: {
  children: ReactNode;
  shown: number;
  total: number;
  onReset: () => void;
  hasFilters: boolean;
}) {
  return (
    <div className="mb-4 border border-[#d9e0dc] bg-white p-3">
      <div className="flex flex-wrap items-end gap-3">{children}</div>
      <div className="mt-2 flex items-center justify-between gap-3 border-t border-[#edf0ee] pt-2 text-xs text-[#617068]">
        <span>
          Showing {shown} of {total}
        </span>
        {hasFilters && (
          <button
            type="button"
            onClick={onReset}
            className="h-8 border border-[#bcc7c1] bg-white px-3 text-xs font-bold text-[#17362b]"
          >
            Clear filters
          </button>
        )}
      </div>
    </div>
  );
}

export function EmptyRow({ colSpan, text }: { colSpan: number; text: string }) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-4 py-4 text-sm text-[#617068]">
        {text}
      </td>
    </tr>
  );
}
