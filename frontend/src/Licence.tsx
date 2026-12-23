import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { activateLicence, ApiError, getLicence, verifyUpdate, type LicenceOut, type UpdateOut } from "./api";

function statusTone(status: string) {
  if (status === "active" || status === "trial") return "border-[#87ad98] bg-[#edf7f1] text-[#1f7252]";
  return "border-[#d6aaa4] bg-[#fff5f3] text-[#7d3029]";
}

export default function Licence({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [licence, setLicence] = useState<LicenceOut | null>(null);
  const [licenceKey, setLicenceKey] = useState("");
  const [updateText, setUpdateText] = useState("");
  const [updateResult, setUpdateResult] = useState<UpdateOut | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setError("");
    try {
      setLicence(await getLicence(token));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to load licence status");
    }
  };

  useEffect(() => { void load(); }, [token]);

  const handleActivate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      const updated = await activateLicence(token, licenceKey.trim());
      setLicence(updated);
      setLicenceKey("");
      setMessage("Licence activated for this computer.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to activate licence");
    } finally { setBusy(false); }
  };

  const handleVerifyUpdate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      setUpdateResult(await verifyUpdate(token, updateText.trim()));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to verify update package");
    } finally { setBusy(false); }
  };

  return (
    <div>
      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
      {message && <p className="mb-4 border-l-4 border-[#1f7252] bg-[#edf7f1] px-3 py-2 text-sm font-semibold text-[#1f7252]">{message}</p>}

      {licence && (
        <>
          <div className={`mb-5 border px-4 py-3 text-sm font-bold ${statusTone(licence.status)}`}>
            {licence.message}
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Status</p><p className="mt-2 font-bold">{licence.status.replace(/_/g, " ")}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Licensee</p><p className="mt-2 font-bold">{licence.licensee ?? "-"}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Licence ID</p><p className="mt-2 font-bold">{licence.licence_id ?? "-"}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Expires</p><p className="mt-2 font-bold">{licence.expires_at ?? "-"}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Days left</p><p className="mt-2 font-bold">{licence.days_left ?? licence.trial_days_left ?? "-"}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4"><p className="text-xs font-bold uppercase text-[#617068]">Trial ends</p><p className="mt-2 font-bold">{licence.trial_ends_at ?? "-"}</p></article>
            <article className="border border-[#d9e0dc] bg-white p-4 md:col-span-2"><p className="text-xs font-bold uppercase text-[#617068]">Machine code</p><p className="mt-2 font-mono font-bold">{licence.machine_code}</p></article>
          </div>
          <p className="mt-3 text-xs text-[#617068]">Shop data is never locked. Licence status is for the owner's records.</p>
        </>
      )}

      {isAdmin && (
        <div className="mt-6 grid gap-5 xl:grid-cols-2">
          <form onSubmit={handleActivate} className="border border-[#d9e0dc] bg-white p-5">
            <h2 className="font-bold">Activate licence</h2>
            <p className="mt-1 text-sm text-[#617068]">Paste the licence file text from the vendor.</p>
            <textarea value={licenceKey} onChange={(event) => setLicenceKey(event.target.value)} required rows={5} className="mt-3 w-full border border-[#bcc7c1] p-2 font-mono text-xs" />
            <button type="submit" disabled={busy || !licenceKey.trim()} className="mt-4 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Activate licence</button>
          </form>

          <form onSubmit={handleVerifyUpdate} className="border border-[#d9e0dc] bg-white p-5">
            <h2 className="font-bold">Verify update package</h2>
            <p className="mt-1 text-sm text-[#617068]">Paste a signed update package to check it before you run the installer.</p>
            <textarea value={updateText} onChange={(event) => setUpdateText(event.target.value)} required rows={5} className="mt-3 w-full border border-[#bcc7c1] p-2 font-mono text-xs" />
            <button type="submit" disabled={busy || !updateText.trim()} className="mt-4 h-10 bg-[#1f7252] px-4 text-sm font-bold text-white disabled:opacity-50">Verify package</button>
            {updateResult && (
              <div className="mt-4 border border-[#d9e0dc] bg-[#f7f9f7] p-3 text-sm">
                <p className="font-bold">Version {updateResult.version} {updateResult.is_newer ? "(newer than this app)" : "(same or older than this app)"}</p>
                <p className="mt-1 text-[#617068]">Current app version: {updateResult.current_version} | Released: {updateResult.released_at}</p>
                {updateResult.notes && <p className="mt-2">{updateResult.notes}</p>}
                {updateResult.sha256 && <p className="mt-2 break-all font-mono text-xs">SHA-256: {updateResult.sha256}</p>}
              </div>
            )}
          </form>
        </div>
      )}
      {!isAdmin && <p className="mt-4 text-sm text-[#617068]">Only the owner can activate a licence or verify updates.</p>}
    </div>
  );
}
