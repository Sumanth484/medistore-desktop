import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  getPrinterSettings,
  getPrinterStatus,
  listPrinterQueues,
  listPrintJobs,
  testPrint,
  updatePrinterSettings,
  type PrintJobOut,
  type PrinterQueueOut,
  type PrinterSettingsOut,
  type PrinterStatusOut,
} from "./api";

const DEFAULTS: PrinterSettingsOut = {
  invoice_printer: "",
  report_printer: "",
  label_printer: "",
  paper_width_mm: 80,
  chars_per_line: 48,
  auto_print: true,
  copies: 1,
  cutter_enabled: false,
  cut_mode: "partial",
  code_page: "cp437",
  feed_lines: 3,
};

export default function PrinterSettings({ token }: { token: string }) {
  const [settings, setSettings] = useState<PrinterSettingsOut>(DEFAULTS);
  const [queues, setQueues] = useState<PrinterQueueOut[]>([]);
  const [status, setStatus] = useState<PrinterStatusOut | null>(null);
  const [jobs, setJobs] = useState<PrintJobOut[]>([]);
  const [error, setError] = useState("");
  const [queueError, setQueueError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [testing, setTesting] = useState(false);
  const [loading, setLoading] = useState(true);

  const loadStatusAndJobs = async () => {
    const [statusResult, jobsResult] = await Promise.all([
      getPrinterStatus(token),
      listPrintJobs(token, 20),
    ]);
    setStatus(statusResult);
    setJobs(jobsResult);
  };

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [settingsResult] = await Promise.all([
        getPrinterSettings(token),
        loadStatusAndJobs(),
      ]);
      setSettings(settingsResult);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load printer settings");
    }
    try {
      setQueues(await listPrinterQueues(token));
      setQueueError("");
    } catch (caught) {
      setQueues([]);
      setQueueError(caught instanceof ApiError ? caught.detail : "Unable to list Windows printers");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, [token]);

  const update = <K extends keyof PrinterSettingsOut>(key: K, value: PrinterSettingsOut[K]) => {
    setSettings((current) => ({ ...current, [key]: value }));
  };

  const refresh = async () => {
    setError("");
    try {
      await loadStatusAndJobs();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to refresh printer status");
    }
  };

  const handleSave = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const saved = await updatePrinterSettings(token, {
        invoice_printer: settings.invoice_printer.trim(),
        paper_width_mm: Number(settings.paper_width_mm),
        chars_per_line: Number(settings.chars_per_line),
        auto_print: settings.auto_print,
        copies: Number(settings.copies),
        cutter_enabled: settings.cutter_enabled,
        cut_mode: settings.cut_mode,
        code_page: settings.code_page,
        feed_lines: Number(settings.feed_lines),
      });
      setSettings(saved);
      setMessage("Printer settings saved.");
      await loadStatusAndJobs();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to save printer settings");
    } finally {
      setBusy(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setError("");
    setMessage("");
    try {
      const job = await testPrint(token);
      setMessage(
        `Test receipt sent to the Windows print queue (job ${job.windows_job_id ?? "-"}). Check the printer for paper output.`,
      );
      await loadStatusAndJobs();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Test print failed");
      try { await loadStatusAndJobs(); } catch { /* keep the test print error */ }
    } finally {
      setTesting(false);
    }
  };

  const queueNames = queues.map((queue) => queue.name);
  const missingPrinter = Boolean(settings.invoice_printer) && !queueNames.includes(settings.invoice_printer);

  return (
    <div className="space-y-5">
      {error && <p role="alert" className="border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      {message && <p role="status" className="border-l-4 border-[#1f7252] bg-[#eef7f1] px-3 py-2 text-sm font-semibold text-[#17362b]">{message}</p>}

      <form onSubmit={handleSave} className="border border-[#d9e0dc] bg-white p-5">
        <h2 className="text-lg font-bold">Thermal invoice printer</h2>
        <p className="mt-1 text-sm text-[#617068]">Install the HPRT Windows driver first, then select the printer queue here.</p>
        {queueError && <p className="mt-3 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{queueError}</p>}

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <label className="text-sm font-semibold md:col-span-2">Installed printer
            <select value={settings.invoice_printer} onChange={(event) => update("invoice_printer", event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
              <option value="">Not selected</option>
              {missingPrinter && <option value={settings.invoice_printer}>{settings.invoice_printer} (not installed)</option>}
              {queues.map((queue) => (
                <option key={queue.name} value={queue.name}>
                  {queue.name}{queue.is_default ? " (default)" : ""}{queue.status_text !== "Ready" ? ` - ${queue.status_text}` : ""}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-semibold">Paper width (mm)
            <input type="number" min="58" max="112" value={settings.paper_width_mm} onChange={(event) => update("paper_width_mm", Number(event.target.value))} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <label className="text-sm font-semibold">Characters per line
            <input type="number" min="24" max="64" value={settings.chars_per_line} onChange={(event) => update("chars_per_line", Number(event.target.value))} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <label className="text-sm font-semibold">Copies
            <input type="number" min="1" max="5" value={settings.copies} onChange={(event) => update("copies", Number(event.target.value))} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <label className="text-sm font-semibold">Feed lines after bill
            <input type="number" min="0" max="10" value={settings.feed_lines} onChange={(event) => update("feed_lines", Number(event.target.value))} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <label className="text-sm font-semibold">Printer code page
            <select value={settings.code_page} onChange={(event) => update("code_page", event.target.value as PrinterSettingsOut["code_page"])} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
              <option value="cp437">CP437 (common ESC/POS default)</option>
              <option value="cp850">CP850</option>
              <option value="cp858">CP858</option>
              <option value="cp1252">Windows-1252</option>
            </select>
          </label>
          <label className="text-sm font-semibold">Cutter mode
            <select value={settings.cut_mode} onChange={(event) => update("cut_mode", event.target.value as "partial" | "full")} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
              <option value="partial">Partial cut</option>
              <option value="full">Full cut</option>
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm font-semibold md:col-span-2">
            <input type="checkbox" checked={settings.auto_print} onChange={(event) => update("auto_print", event.target.checked)} />
            Print the receipt automatically after each saved bill
          </label>
          <label className="flex items-center gap-2 text-sm font-semibold md:col-span-2">
            <input type="checkbox" checked={settings.cutter_enabled} onChange={(event) => update("cutter_enabled", event.target.checked)} />
            Send cutter command (enable only after testing this printer model)
          </label>
        </div>

        <div className="mt-5 flex flex-wrap gap-2">
          <button type="submit" disabled={busy || loading} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">{busy ? "Saving..." : "Save printer settings"}</button>
          <button type="button" onClick={() => { void handleTest(); }} disabled={testing || busy} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold disabled:cursor-not-allowed disabled:opacity-50">{testing ? "Sending test..." : "Test print"}</button>
          <button type="button" onClick={() => { void refresh(); }} disabled={busy || testing} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold disabled:cursor-not-allowed disabled:opacity-50">Refresh status</button>
        </div>
      </form>

      <section className="border border-[#d9e0dc] bg-white p-5">
        <h2 className="font-bold">Printer status</h2>
        {status ? (
          <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
            <div><p className="text-xs font-bold uppercase text-[#617068]">Printer</p><p className="mt-1 font-bold">{status.printer_name || "Not configured"}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">State</p><p className={`mt-1 font-bold ${status.online ? "text-[#1f7252]" : "text-[#a33a32]"}`}>{status.online ? "Online" : status.configured ? "Not ready" : "Not configured"}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">Windows status</p><p className="mt-1 font-semibold">{status.status_text}</p></div>
            <div><p className="text-xs font-bold uppercase text-[#617068]">Jobs in queue</p><p className="mt-1 font-semibold">{status.pending_jobs}</p></div>
            <div className="sm:col-span-2"><p className="text-xs font-bold uppercase text-[#617068]">Message</p><p className="mt-1 font-semibold">{status.message}</p></div>
          </div>
        ) : (
          <p className="mt-3 text-sm text-[#617068]">Loading status...</p>
        )}
        <p className="mt-3 text-xs text-[#617068]">Windows spooler status can be incomplete on some USB drivers. "Submitted" means Windows accepted the job; it does not confirm that paper came out.</p>
      </section>

      <section className="overflow-x-auto border border-[#d9e0dc] bg-white">
        <div className="border-b border-[#d9e0dc] px-5 py-4">
          <h2 className="font-bold">Recent print jobs</h2>
          <p className="mt-1 text-xs text-[#617068]">Each print request is one attempt. Failed attempts stay here so you can see retries.</p>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
            <tr><th className="px-4 py-3">Time</th><th className="px-4 py-3">Invoice / test</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Attempt</th><th className="px-4 py-3">Copies</th><th className="px-4 py-3">Windows job</th><th className="px-4 py-3">Error</th></tr>
          </thead>
          <tbody>
            {jobs.length === 0 ? (
              <tr><td colSpan={7} className="px-4 py-4 text-sm text-[#617068]">No print jobs yet.</td></tr>
            ) : jobs.map((job) => (
              <tr key={job.id} className="border-t border-[#e7ece9]">
                <td className="px-4 py-3 whitespace-nowrap">{new Date(job.created_at).toLocaleString()}</td>
                <td className="px-4 py-3 font-bold">{job.invoice_no ?? "Test receipt"}</td>
                <td className={`px-4 py-3 font-bold ${job.status === "submitted" ? "text-[#1f7252]" : "text-[#a33a32]"}`}>{job.status === "submitted" ? "Submitted to Windows" : "Failed"}</td>
                <td className="px-4 py-3">{job.attempt}</td>
                <td className="px-4 py-3">{job.copies}</td>
                <td className="px-4 py-3">{job.windows_job_id ?? "-"}</td>
                <td className="px-4 py-3 text-xs text-[#7d3029]">{job.error_message ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
