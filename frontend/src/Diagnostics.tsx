import { useEffect, useState } from "react";

import { ApiError, getDiagnostics, runJobs, type DiagnosticsOut, type JobRunOut } from "./api";

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

export default function Diagnostics({ token }: { token: string }) {
  const [diagnostics, setDiagnostics] = useState<DiagnosticsOut | null>(null);
  const [jobResult, setJobResult] = useState<JobRunOut | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try {
      setDiagnostics(await getDiagnostics(token));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load diagnostics");
    }
  };

  useEffect(() => { void load(); }, [token]);

  const handleRun = async (runBackup: boolean) => {
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await runJobs(token, runBackup);
      setJobResult(result);
      setMessage(`Job pass done. Integrity: ${result.integrity_ok ? "OK" : "failed"}. Sessions revoked: ${result.sessions_revoked}. Backup: ${result.backup ?? "none"}.`);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to run jobs");
    } finally { setBusy(false); }
  };

  const integrity = diagnostics?.integrity;

  return (
    <div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      {message && <p className="mb-4 border-l-4 border-[#1f7252] bg-[#edf7f1] px-3 py-2 text-sm font-semibold text-[#1f7252]">{message}</p>}

      {integrity && (
        <div className={`mb-5 border px-4 py-3 text-sm font-bold ${integrity.ok ? "border-[#87ad98] bg-[#edf7f1] text-[#1f7252]" : "border-[#d6aaa4] bg-[#fff5f3] text-[#a33a32]"}`}>
          {integrity.ok ? `All checks passed at ${new Date(integrity.checked_at).toLocaleString()}` : `Integrity check failed at ${new Date(integrity.checked_at).toLocaleString()}`}
          {!integrity.ok && (
            <ul className="mt-2 list-disc pl-5 font-semibold">
              {!integrity.database_ok && <li>Database integrity check failed.</li>}
              {!integrity.stock_ok && <li>Batch stock differs from the stock ledger: {integrity.mismatched_batches.join("; ")}</li>}
              {!integrity.audit_ok && <li>Audit hash chain is broken.</li>}
            </ul>
          )}
        </div>
      )}

      {diagnostics && (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">App version</p><p className="mt-2 font-bold">{diagnostics.app_version}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Schema revision</p><p className="mt-2 font-bold">{diagnostics.schema_revision}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Database size</p><p className="mt-2 font-bold">{formatBytes(diagnostics.database_size_bytes)}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Backups</p><p className="mt-2 font-bold">{diagnostics.backup_count}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Audit entries</p><p className="mt-2 font-bold">{diagnostics.integrity.audit_entries}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Licence</p><p className="mt-2 font-bold">{diagnostics.licence.status.replace(/_/g, " ")}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4 md:col-span-2"><p className="text-xs font-bold uppercase text-[#617068]">Latest backup</p><p className="mt-2 break-all font-bold">{diagnostics.latest_backup ? `${diagnostics.latest_backup.file_name} (${new Date(diagnostics.latest_backup.created_at).toLocaleString()})` : "No backup yet"}</p></article>
          </div>

          <div className="mt-5 grid gap-5 xl:grid-cols-2">
            <article className="overflow-x-auto border border-[#d9e0dc] bg-white">
              <div className="border-b border-[#d9e0dc] px-4 py-3 font-bold">Row counts</div>
              <table className="w-full text-left text-sm">
                <tbody>
                  {Object.entries(diagnostics.counts).map(([name, count]) => (
                    <tr key={name} className="border-t border-[#e7ece9] first:border-t-0">
                      <td className="px-4 py-2 text-[#617068]">{name.replace(/_/g, " ")}</td>
                      <td className="px-4 py-2 text-right font-bold">{count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </article>
            <article className="border border-[#d9e0dc] bg-white p-5">
              <h2 className="font-bold">Run maintenance jobs now</h2>
              <p className="mt-1 text-sm text-[#617068]">Checks database, stock ledger and audit chain, clears expired sessions and optionally writes a backup.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" disabled={busy} onClick={() => handleRun(false)} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold disabled:opacity-50">Run checks</button>
                <button type="button" disabled={busy} onClick={() => handleRun(true)} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Run checks and backup</button>
              </div>
              {jobResult && <p className="mt-3 text-xs text-[#617068]">Last pass: {new Date(jobResult.ran_at).toLocaleString()}</p>}
              <p className="mt-4 break-all font-mono text-xs text-[#617068]">Audit head: {diagnostics.integrity.audit_head_hash}</p>
            </article>
          </div>
        </>
      )}
      {!diagnostics && !error && <p className="text-sm font-semibold text-[#617068]">Loading diagnostics...</p>}
    </div>
  );
}
