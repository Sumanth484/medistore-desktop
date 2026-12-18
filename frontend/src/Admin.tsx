import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import {
  ApiError,
  createUser,
  listAudit,
  listRoles,
  listUsers,
  resetPassword,
  unlockUser,
  updateRolePermissions,
  updateUser,
  verifyAudit,
  type AuditEntryOut,
  type AuditVerifyResponse,
  type RoleOut,
  type UserOut,
} from "./api";

type Tab = "staff" | "roles" | "audit";

function Button({ children, onClick, disabled = false, secondary = false }: {
  children: ReactNode;
  onClick?: () => void;
  disabled?: boolean;
  secondary?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`h-9 px-3 text-sm font-bold ${secondary ? "border border-[#bcc7c1] bg-white" : "bg-[#1f7252] text-white"} disabled:cursor-not-allowed disabled:opacity-50`}
    >
      {children}
    </button>
  );
}

export default function Admin({ token }: { token: string }) {
  const [tab, setTab] = useState<Tab>("staff");
  const [users, setUsers] = useState<UserOut[]>([]);
  const [roles, setRoles] = useState<RoleOut[]>([]);
  const [audit, setAudit] = useState<AuditEntryOut[]>([]);
  const [auditCheck, setAuditCheck] = useState<AuditVerifyResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showCreate, setShowCreate] = useState(false);

  const [fullName, setFullName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState("Cashier");
  const [mustChangePassword, setMustChangePassword] = useState(true);

  const loadUsers = () => listUsers(token).then(setUsers);
  const loadRoles = () => listRoles(token).then(setRoles);
  const loadAudit = () => Promise.all([listAudit(token), verifyAudit(token)]).then(([rows, check]) => {
    setAudit(rows);
    setAuditCheck(check);
  });

  useEffect(() => {
    setError("");
    if (tab === "staff") loadUsers().catch(handleLoadError);
    if (tab === "roles") loadRoles().catch(handleLoadError);
    if (tab === "audit") loadAudit().catch(handleLoadError);
  }, [tab, token]);

  function handleLoadError(caught: unknown) {
    setError(caught instanceof ApiError ? caught.detail : "Unable to load this administration view");
  }

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await createUser(token, username.trim(), fullName.trim(), password, roleName, mustChangePassword);
      setShowCreate(false);
      setFullName("");
      setUsername("");
      setPassword("");
      await loadUsers();
    } catch (caught) {
      handleLoadError(caught);
    } finally {
      setBusy(false);
    }
  };

  const changeUser = async (user: UserOut, changes: { role?: string; is_active?: boolean }) => {
    setBusy(true);
    setError("");
    try {
      await updateUser(token, user.id, changes);
      await loadUsers();
    } catch (caught) {
      handleLoadError(caught);
    } finally {
      setBusy(false);
    }
  };

  const resetUserPassword = async (user: UserOut) => {
    const newPassword = window.prompt(`Enter a new temporary password for ${user.username}`);
    if (!newPassword) return;
    setBusy(true);
    setError("");
    try {
      await resetPassword(token, user.id, newPassword);
      await loadUsers();
    } catch (caught) {
      handleLoadError(caught);
    } finally {
      setBusy(false);
    }
  };

  const unlock = async (user: UserOut) => {
    setBusy(true);
    setError("");
    try {
      await unlockUser(token, user.id);
      await loadUsers();
    } catch (caught) {
      handleLoadError(caught);
    } finally {
      setBusy(false);
    }
  };

  const toggleRolePermission = async (role: RoleOut, permission: string) => {
    const permissions = role.permissions.includes(permission)
      ? role.permissions.filter((item) => item !== permission)
      : [...role.permissions, permission];
    setBusy(true);
    setError("");
    try {
      await updateRolePermissions(token, role.id, permissions);
      await loadRoles();
    } catch (caught) {
      handleLoadError(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <div className="mb-6 flex items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Administration</p>
          <h1 className="mt-1 text-2xl font-semibold">Users and access</h1>
        </div>
        {tab === "staff" && <Button onClick={() => setShowCreate(true)} secondary={false}>Add staff</Button>}
      </div>

      <div className="mb-5 flex border-b border-[#d9e0dc]">
        {([["staff", "Staff"], ["roles", "Roles"], ["audit", "Audit"]] as const).map(([key, label]) => (
          <button key={key} type="button" onClick={() => setTab(key)} className={`h-11 border-b-2 px-4 text-sm font-bold ${tab === key ? "border-[#1f7252] text-[#17362b]" : "border-transparent text-[#617068]"}`}>
            {label}
          </button>
        ))}
      </div>

      {error && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

      {tab === "staff" && (
        <>
          {showCreate && (
            <form onSubmit={handleCreate} className="mb-5 border border-[#d9e0dc] bg-white p-5">
              <div className="grid gap-4 md:grid-cols-2">
                <label className="text-sm font-semibold">Full name
                  <input value={fullName} onChange={(event) => setFullName(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Username
                  <input value={username} onChange={(event) => setUsername(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Temporary password
                  <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" />
                </label>
                <label className="text-sm font-semibold">Role
                  <select value={roleName} onChange={(event) => setRoleName(event.target.value)} className="mt-2 h-10 w-full border border-[#bcc7c1] bg-white px-3">
                    {roles.length ? roles.map((role) => <option key={role.id} value={role.name}>{role.name}</option>) : ["Owner", "Manager", "Pharmacist", "Cashier", "Inventory"].map((role) => <option key={role}>{role}</option>)}
                  </select>
                </label>
              </div>
              <label className="mt-4 flex items-center gap-2 text-sm">
                <input type="checkbox" checked={mustChangePassword} onChange={(event) => setMustChangePassword(event.target.checked)} />
                Require password change at next sign-in
              </label>
              <div className="mt-5 flex gap-2">
                <Button disabled={busy}>Create staff</Button>
                <span className="contents"><Button secondary onClick={() => setShowCreate(false)}>Cancel</Button></span>
              </div>
            </form>
          )}
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm">
              <thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Staff</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Actions</th></tr></thead>
              <tbody>{users.map((user) => (
                <tr key={user.id} className="border-t border-[#e7ece9]">
                  <td className="px-4 py-3"><div className="font-bold">{user.full_name}</div><div className="text-xs text-[#617068]">{user.username}</div></td>
                  <td className="px-4 py-3"><select value={user.role} disabled={busy} onChange={(event) => changeUser(user, { role: event.target.value })} className="h-9 border border-[#bcc7c1] bg-white px-2"><option>Owner</option><option>Manager</option><option>Pharmacist</option><option>Cashier</option><option>Inventory</option></select></td>
                  <td className="px-4 py-3"><span className={user.is_active ? "text-[#1f7252]" : "text-[#a33a32]"}>{user.is_active ? "Active" : "Disabled"}</span>{user.locked_until && <div className="text-xs text-[#a33a32]">Locked</div>}</td>
                  <td className="px-4 py-3"><div className="flex gap-2"><Button secondary disabled={busy} onClick={() => resetUserPassword(user)}>Reset password</Button>{user.locked_until && <Button secondary disabled={busy} onClick={() => unlock(user)}>Unlock</Button>}<Button secondary disabled={busy} onClick={() => changeUser(user, { is_active: !user.is_active })}>{user.is_active ? "Disable" : "Enable"}</Button></div></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}

      {tab === "roles" && (
        <div className="grid gap-4">
          {roles.map((role) => (
            <article key={role.id} className="border border-[#d9e0dc] bg-white p-5">
              <div className="mb-4"><h2 className="font-bold">{role.name}</h2><p className="text-sm text-[#617068]">{role.description}</p></div>
              <div className="grid gap-3 md:grid-cols-2">
                {["sales.bill", "sales.sell_scheduled", "sales.discount_above_limit", "sales.cancel_or_refund", "purchases.post", "stock.adjust", "reports.view_cost_and_profit", "catalogue.manage", "admin.users_licence_restore"].map((permission) => (
                  <label key={permission} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={role.permissions.includes(permission)} disabled={busy} onChange={() => toggleRolePermission(role, permission)} />
                    {permission}
                  </label>
                ))}
              </div>
              {!role.is_system && <p className="mt-3 text-xs text-[#76877f]">Custom role</p>}
            </article>
          ))}
        </div>
      )}

      {tab === "audit" && (
        <>
          {auditCheck && <div className={`mb-5 border px-4 py-3 text-sm font-bold ${auditCheck.valid ? "border-[#87ad98] bg-[#edf7f1] text-[#1f7252]" : "border-[#d6aaa4] bg-[#fff5f3] text-[#a33a32]"}`}>{auditCheck.valid ? `Audit chain verified: ${auditCheck.entries} entries` : `Audit chain broken at sequence ${auditCheck.broken_at_seq}`}</div>}
          <div className="overflow-x-auto border border-[#d9e0dc] bg-white">
            <table className="w-full text-left text-sm"><thead className="bg-[#eef2ef] text-xs uppercase text-[#617068]"><tr><th className="px-4 py-3">Sequence</th><th className="px-4 py-3">Time</th><th className="px-4 py-3">User</th><th className="px-4 py-3">Action</th><th className="px-4 py-3">Summary</th></tr></thead>
              <tbody>{audit.map((entry) => <tr key={entry.id} className="border-t border-[#e7ece9]"><td className="px-4 py-3">{entry.seq}</td><td className="px-4 py-3">{new Date(entry.created_at).toLocaleString()}</td><td className="px-4 py-3">{entry.username ?? "System"}</td><td className="px-4 py-3">{entry.action}</td><td className="px-4 py-3">{entry.summary}</td></tr>)}</tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
