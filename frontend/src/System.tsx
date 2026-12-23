import { useEffect, useState } from "react";

import { ApiError, getHealth, getSettings, listBatches, listUsers, type BatchOut, type HealthResponse, type SettingsResponse, type UserOut } from "./api";
import Backups from "./Backups";
import Diagnostics from "./Diagnostics";
import Licence from "./Licence";

type Tab = "health" | "expiry" | "backup" | "printers" | "setup" | "backups" | "licence" | "diagnostics";

export default function System({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [tab, setTab] = useState<Tab>("health");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [batches, setBatches] = useState<BatchOut[]>([]);
  const [users, setUsers] = useState<UserOut[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      getHealth(),
      getSettings(token),
      listBatches(token),
      isAdmin ? listUsers(token) : Promise.resolve([]),
    ]).then(([healthResult, settingsResult, batchRows, userRows]) => {
      setHealth(healthResult);
      setSettings(settingsResult);
      setBatches(batchRows);
      setUsers(userRows);
    }).catch((caught) => setError(caught instanceof ApiError ? caught.detail : "Unable to load system status"));
  }, [token, isAdmin]);

  const today = new Date();
  const in30 = new Date(today.getTime() + 30 * 86400000).toISOString().slice(0, 10);
  const in60 = new Date(today.getTime() + 60 * 86400000).toISOString().slice(0, 10);
  const in90 = new Date(today.getTime() + 90 * 86400000).toISOString().slice(0, 10);
  const todayText = today.toISOString().slice(0, 10);
  const expired = batches.filter((batch) => batch.expiry_date < todayText && batch.qty_on_hand > 0);
  const next30 = batches.filter((batch) => batch.expiry_date >= todayText && batch.expiry_date <= in30 && batch.qty_on_hand > 0);
  const next60 = batches.filter((batch) => batch.expiry_date > in30 && batch.expiry_date <= in60 && batch.qty_on_hand > 0);
  const next90 = batches.filter((batch) => batch.expiry_date > in60 && batch.expiry_date <= in90 && batch.qty_on_hand > 0);

  const printer = settings?.printers as Record<string, unknown> | undefined;
  const backup = settings?.backup_targets as Record<string, unknown> | undefined;
  const profile = settings?.shop_profile as Record<string, unknown> | undefined;
  const gst = settings?.gst as Record<string, unknown> | undefined;

  const checklist = [
    ["Owner account", users.some((user) => user.role === "Owner")],
    ["Shop profile", Boolean(profile && String(profile.shop_name ?? ""))],
    ["GST details", Boolean(gst && String(gst.gstin ?? ""))],
    ["Invoice printer", Boolean(printer && String(printer.invoice_printer ?? ""))],
    ["Backup target", Boolean(backup && (String(backup.local_folder ?? "") || String(backup.usb_folder ?? "")))],
  ];
  const expiryGroups: { label: string; rows: BatchOut[] }[] = [
    { label: "Expired", rows: expired },
    { label: "Next 30 days", rows: next30 },
    { label: "31-60 days", rows: next60 },
    { label: "61-90 days", rows: next90 },
  ];
  const backupLocations: { label: string; value: unknown }[] = [
    { label: "Local folder", value: backup?.local_folder },
    { label: "USB folder", value: backup?.usb_folder },
    { label: "Cloud folder", value: backup?.cloud_folder },
  ];
  const printerLocations: { label: string; value: unknown }[] = [
    { label: "Invoice printer", value: printer?.invoice_printer },
    { label: "Report printer", value: printer?.report_printer },
    { label: "Label printer", value: printer?.label_printer },
  ];

  return (
    <section>
      <div className="mb-6"><p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">System</p><h1 className="mt-1 text-2xl font-semibold">Health and operational readiness</h1></div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      <div className="mb-5 flex overflow-x-auto border-b border-[#d9e0dc]">{([["health", "System health"], ["expiry", "Expiry alerts"], ["backup", "Backup readiness"], ["printers", "Printer readiness"], ["setup", "First-run setup"], ["backups", "Backup and restore"], ["licence", "Licence and updates"], ["diagnostics", "Diagnostics"]] as const).map(([key, label]) => <button type="button" key={key} onClick={() => setTab(key)} className={`h-11 whitespace-nowrap border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>{label}</button>)}</div>

      {tab === "health" && <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{[
        ["Application", health?.app ?? "-"],
        ["Version", health?.version ?? "-"],
        ["API status", health?.status ?? "Unavailable"],
        ["Database", health?.database ?? "Unavailable"],
      ].map(([label, value]) => <article key={label} className="border border-[#d9e0dc] bg-white p-5"><p className="text-xs font-bold uppercase text-[#617068]">{label}</p><p className="mt-2 text-xl font-bold">{value}</p></article>)}</div>}

      {tab === "expiry" && <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{expiryGroups.map(({ label, rows }) => <article key={label} className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">{label}</p><p className="mt-2 text-2xl font-bold">{rows.length}</p><div className="mt-3 max-h-64 space-y-2 overflow-y-auto">{rows.map((batch) => <div key={batch.id} className="border-t border-[#edf0ee] pt-2 text-sm"><div className="font-bold">{batch.product_name}</div><div className="text-xs text-[#617068]">{batch.batch_no} - {batch.expiry_date} - {batch.qty_on_hand} units</div></div>)}</div></article>)}</div>}

      {tab === "backup" && <div className="grid gap-4 md:grid-cols-3">{backupLocations.map(({ label, value }) => <article key={label} className="border border-[#d9e0dc] bg-white p-5"><p className="text-xs font-bold uppercase text-[#617068]">{label}</p><p className="mt-2 break-all text-sm font-bold">{value ? String(value) : "Not configured"}</p></article>)}</div>}

      {tab === "printers" && <div className="grid gap-4 md:grid-cols-3">{printerLocations.map(({ label, value }) => <article key={label} className="border border-[#d9e0dc] bg-white p-5"><p className="text-xs font-bold uppercase text-[#617068]">{label}</p><p className="mt-2 text-sm font-bold">{value ? String(value) : "Not configured"}</p></article>)}</div>}

      {tab === "setup" && <div className="max-w-3xl border border-[#d9e0dc] bg-white"><div className="border-b border-[#d9e0dc] px-5 py-4"><h2 className="font-bold">First-run readiness checklist</h2></div>{checklist.map(([label, complete]) => <div key={String(label)} className="flex items-center justify-between border-b border-[#edf0ee] px-5 py-4 text-sm"><span className="font-semibold">{label}</span><span className={complete ? "font-bold text-[#1f7252]" : "font-bold text-[#a33a32]"}>{complete ? "Ready" : "Needs setup"}</span></div>)}</div>}

      {tab === "backups" && <Backups token={token} />}

      {tab === "licence" && <Licence token={token} isAdmin={isAdmin} />}

      {tab === "diagnostics" && <Diagnostics token={token} />}
    </section>
  );
}
