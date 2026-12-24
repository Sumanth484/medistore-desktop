import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, getSettings, updateSettingsGroup, type SettingsResponse } from "./api";
import PrinterSettings from "./PrinterSettings";

const groups = ["shop_profile", "gst", "drug_licences", "invoice_layout", "printers", "backup_targets"] as const;

export default function Settings({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [group, setGroup] = useState<(typeof groups)[number]>("shop_profile");
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try { const result = await getSettings(token); setSettings(result); setDraft(result[group] as Record<string, unknown>); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to load settings"); }
  };

  useEffect(() => { void load(); }, [token]);
  useEffect(() => { if (settings) setDraft(settings[group] as Record<string, unknown>); }, [group, settings]);

  const labels: Record<string, string> = { shop_profile: "Shop profile", gst: "GST", drug_licences: "Drug licences", invoice_layout: "Invoice layout", printers: "Printers", backup_targets: "Backup targets" };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault(); if (!isAdmin) return;
    setBusy(true); setError("");
    try { await updateSettingsGroup(token, group, draft); await load(); }
    catch (caught) { setError(caught instanceof ApiError ? caught.detail : "Unable to save settings"); } finally { setBusy(false); }
  };

  const setField = (key: string, value: unknown) => setDraft((current) => ({ ...current, [key]: value }));

  return (
    <section><div className="mb-6"><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Administration</p><h1 className="mt-1 text-2xl font-semibold">Shop settings</h1></div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      <div className="grid gap-5 md:grid-cols-[220px_1fr]"><aside className="border border-[#d9e0dc] bg-white">{groups.map((item) => <button type="button" key={item} onClick={() => setGroup(item)} className={`block h-11 w-full border-b border-[#edf0ee] px-4 text-left text-sm font-bold ${group === item ? "bg-[#eef2ef] text-[#17362b]" : "text-[#617068]"}`}>{labels[item]}</button>)}</aside>
        {group === "printers" ? (
          <PrinterSettings token={token} />
        ) : (
  <form onSubmit={handleSave} className="border border-[#d9e0dc] bg-white p-5"><div className="grid gap-4 md:grid-cols-2">{Object.entries(draft).map(([key, value]) => {
            if (typeof value === "boolean") return <label key={key} className="flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={value} disabled={!isAdmin} onChange={(event) => setField(key, event.target.checked)} />{key.replaceAll("_", " ")}</label>;
            if (key.includes("paper_size")) return <label key={key} className="text-sm font-semibold">{key.replaceAll("_", " ")}<select value={String(value)} disabled={!isAdmin} onChange={(event) => setField(key, event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3"><option value="80mm">80mm</option><option value="A4">A4</option><option value="A5">A5</option></select></label>;
            return <label key={key} className="text-sm font-semibold">{key.replaceAll("_", " ")}<input type={key.includes("date") || key.includes("until") ? "date" : key === "copies" ? "number" : "text"} value={value == null ? "" : String(value)} disabled={!isAdmin} onChange={(event) => setField(key, event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>;
          })}</div>{Object.keys(draft).length > 0 && <button type="submit" disabled={busy || !isAdmin} className="mt-5 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Save settings</button>}</form>
        )}
      </div>
    </section>
  );
}
