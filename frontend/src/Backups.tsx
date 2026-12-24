import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import {
  ApiError,
  createBackup,
  deleteBackup,
  getBackupPassphrase,
  listBackups,
  restoreBackup,
  type BackupOut,
} from "./api";
import { EmptyRow, FilterBar, SearchInput, matchesQuery } from "./ListFilters";

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

export default function Backups({ token }: { token: string }) {
  const [backups, setBackups] = useState<BackupOut[]>([]);
  const [createPassphrase, setCreatePassphrase] = useState("");
  const [appPassphrase, setAppPassphrase] = useState("");
  const [restoreFile, setRestoreFile] = useState("");
  const [restorePath, setRestorePath] = useState("");
  const [restorePassphrase, setRestorePassphrase] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [backupSearch, setBackupSearch] = useState("");

  const load = async () => {
    setError("");
    try {
      const rows = await listBackups(token);
      setBackups(rows);
      if (!restoreFile && rows.length > 0) setRestoreFile(rows[0].file_name);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load backups");
    }
  };

  useEffect(() => { void load(); }, [token]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const created = await createBackup(token, createPassphrase.trim() || null);
      setCreatePassphrase("");
      setMessage(`Backup created: ${created.file_name} (${formatBytes(created.size_bytes)})`);
      await load();
      setRestoreFile(created.file_name);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to create backup");
    } finally { setBusy(false); }
  };

  const handleShowPassphrase = async () => {
    setError("");
    try {
      const result = await getBackupPassphrase(token);
      setAppPassphrase(result.passphrase);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to read the app passphrase");
    }
  };

  const handleRestore = async (event: FormEvent) => {
    event.preventDefault();
    const target = restorePath.trim();
    if (!target && !restoreFile) {
      setError("Choose a backup or enter a file path.");
      return;
    }
    const label = target || restoreFile;
    if (!window.confirm(`Restore the database from ${label}? The current data will be replaced. A safety copy is kept.`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await restoreBackup(token, {
        passphrase: restorePassphrase,
        file_name: target ? null : restoreFile,
        path: target || null,
      });
      setMessage(`${result.message} Safety copy: ${result.safety_copy}`);
      setRestorePassphrase("");
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to restore backup");
    } finally { setBusy(false); }
  };

  const handleDelete = async (fileName: string) => {
    if (!window.confirm(`Delete backup ${fileName}?`)) return;
    setBusy(true); setError(""); setMessage("");
    try {
      await deleteBackup(token, fileName);
      if (restoreFile === fileName) setRestoreFile("");
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to delete backup");
    } finally { setBusy(false); }
  };

  const filteredBackups = backups.filter((item) =>
    matchesQuery(backupSearch, [
      item.file_name,
      item.label,
      item.schema_revision,
      item.created_at.slice(0, 10),
      ...item.copied_to,
    ]),
  );

  return (
    <div>
      <div className="grid gap-5 xl:grid-cols-2">
        <form onSubmit={handleCreate} className="border border-[#d9e0dc] bg-white p-5">
          <h2 className="font-bold">Create backup</h2>
          <p className="mt-1 text-sm text-[#617068]">Leave the passphrase empty to use the app-managed passphrase.</p>
          <label className="mt-4 block text-sm font-semibold">Backup passphrase (optional)
            <input type="password" value={createPassphrase} onChange={(event) => setCreatePassphrase(event.target.value)} minLength={8} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <button type="submit" disabled={busy} className="mt-4 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Create backup now</button>
          <div className="mt-4 border-t border-[#e7ece9] pt-4">
            <button type="button" onClick={handleShowPassphrase} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Show app passphrase</button>
            {appPassphrase && <p className="mt-3 break-all border border-[#d9e0dc] bg-[#f7f9f7] px-3 py-2 font-mono text-sm">{appPassphrase}</p>}
            <p className="mt-2 text-xs text-[#617068]">Write the passphrase down and keep it away from the shop PC. A restore on a new computer needs it.</p>
          </div>
        </form>

        <form onSubmit={handleRestore} className="border border-[#d9e0dc] bg-white p-5">
          <h2 className="font-bold">Restore from backup</h2>
          <label className="mt-4 block text-sm font-semibold">Backup on this computer
            <select value={restoreFile} onChange={(event) => setRestoreFile(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
              <option value="">Select a backup</option>
              {backups.map((item) => <option key={item.file_name} value={item.file_name}>{item.file_name}</option>)}
            </select>
          </label>
          <label className="mt-4 block text-sm font-semibold">Or file path (for example a USB copy)
            <input value={restorePath} onChange={(event) => setRestorePath(event.target.value)} placeholder="Copy the backup file path here" className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <label className="mt-4 block text-sm font-semibold">Backup passphrase
            <input type="password" value={restorePassphrase} onChange={(event) => setRestorePassphrase(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
          </label>
          <button type="submit" disabled={busy || !restorePassphrase} className="mt-4 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Restore database</button>
          <p className="mt-2 text-xs text-[#617068]">Restore checks the passphrase and integrity first, keeps a safety copy, then replaces the live data.</p>
        </form>
      </div>

      {message && <p className="mt-4 border-l-4 border-[#1f7252] bg-[#edf7f1] px-3 py-2 text-sm font-semibold text-[#1f7252]">{message}</p>}
      {error && <p role="alert" className="mt-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

      <div className="mt-6">
        <h2 className="mb-3 font-bold">Saved backups</h2>
        <FilterBar
          shown={filteredBackups.length}
          total={backups.length}
          hasFilters={Boolean(backupSearch)}
          onReset={() => setBackupSearch("")}
        >
          <SearchInput value={backupSearch} onChange={setBackupSearch} placeholder="Search backup file, label, revision or date" />
        </FilterBar>
      </div>
      <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
        <table className="w-full text-left text-sm">
          <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]">
            <tr>
              <th className="px-4 py-3">File</th>
              <th className="px-4 py-3">Created</th>
              <th className="px-4 py-3">Size</th>
              <th className="px-4 py-3">Label</th>
              <th className="px-4 py-3">Revision</th>
              <th className="px-4 py-3">Stock value</th>
              <th className="px-4 py-3">Copied to</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {filteredBackups.length === 0 ? (
              <EmptyRow colSpan={8} text={backups.length === 0 ? "No backups yet." : "No backups match this search."} />
            ) : filteredBackups.map((item) => (
              <tr key={item.file_name} className="border-t border-[#e7ece9]">
                <td className="px-4 py-3 font-bold break-all">{item.file_name}</td>
                <td className="px-4 py-3">{new Date(item.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">{formatBytes(item.size_bytes)}</td>
                <td className="px-4 py-3">{item.label || "-"}</td>
                <td className="px-4 py-3">{item.schema_revision || "-"}</td>
                <td className="px-4 py-3">{`₹${(item.stock_value_paise / 100).toFixed(2)}`}</td>
                <td className="px-4 py-3 text-xs text-[#617068]">{item.copied_to.length ? item.copied_to.join(", ") : "-"}</td>
                <td className="px-4 py-3">
                  <button type="button" disabled={busy} onClick={() => { setRestoreFile(item.file_name); setRestorePath(""); }} className="h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold">Use for restore</button>
                  <button type="button" disabled={busy} onClick={() => handleDelete(item.file_name)} className="ml-2 h-9 border border-[#bcc7c1] bg-white px-3 text-sm font-bold text-[#a33a32]">Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
