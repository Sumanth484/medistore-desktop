import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { activateLicence, ApiError, changePassword, getCurrentUser, getLicenceBootstrap, login, logout, revalidateLicence, setupOwner, unlock, type LicenceBootstrapOut, type UserInfo } from "./api";
import Admin from "./Admin";
import Catalogue from "./Catalogue";
import Purchases from "./Purchases";
import Billing from "./Billing";
import Customers from "./Customers";
import Cash from "./Cash";
import Inventory from "./Inventory";
import Alerts from "./Alerts";
import Configuration from "./Configuration";
import Settings from "./Settings";
import Reports from "./Reports";
import System from "./System";
import type { ModuleKey, NavTarget } from "./navigation";

const TOKEN_KEY = "medistore.sessionToken";
const USER_KEY = "medistore.sessionUser";
const IDLE_MINUTES = 5;

function readStoredUser(): UserInfo | null {
  try {
    const value = sessionStorage.getItem(USER_KEY);
    return value ? (JSON.parse(value) as UserInfo) : null;
  } catch {
    return null;
  }
}

function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<UserInfo | null>(readStoredUser);
  const [locked, setLocked] = useState(false);
  const [checkingSession, setCheckingSession] = useState(Boolean(token));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [setupMode, setSetupMode] = useState(false);
  const [setupName, setSetupName] = useState("");
  const [showPasswordForm, setShowPasswordForm] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [activeModule, setActiveModuleState] = useState<ModuleKey>("home");
  const [licenceBootstrap, setLicenceBootstrap] = useState<LicenceBootstrapOut | null>(null);
  const [checkingLicence, setCheckingLicence] = useState(true);
  const [licenceKey, setLicenceKey] = useState("");
  const [licenceBusy, setLicenceBusy] = useState(false);
  const [navTarget, setNavTarget] = useState<{ module: ModuleKey; target: NavTarget; seq: number } | null>(null);
  const setActiveModule = (module: ModuleKey) => {
    setActiveModuleState(module);
    setNavTarget(null);
  };
  const navigate = (module: ModuleKey, target: NavTarget = {}) => {
    setActiveModuleState(module);
    setNavTarget({ module, target, seq: Date.now() });
  };
  const idleTimer = useRef<number | undefined>(undefined);

  const clearSession = () => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(USER_KEY);
    setToken(null);
    setUser(null);
    setLocked(false);
  };

  useEffect(() => {
    const refreshLicence = () => {
      getLicenceBootstrap()
        .then(setLicenceBootstrap)
        .catch((caught: unknown) => {
          setLicenceBootstrap({
            state: "invalid_certificate",
            read_only: true,
            message: caught instanceof ApiError ? caught.detail : "Unable to check licence status",
            device_id: null,
            fingerprint_hint: "",
            trial_ends_at: null,
          });
        })
        .finally(() => setCheckingLicence(false));
    };
    refreshLicence();
    window.addEventListener("focus", refreshLicence);
    return () => window.removeEventListener("focus", refreshLicence);
  }, []);

  useEffect(() => {
    if (!token) {
      setCheckingSession(false);
      return;
    }

    getCurrentUser(token)
      .then((currentUser) => {
        setUser(currentUser);
        sessionStorage.setItem(USER_KEY, JSON.stringify(currentUser));
      })
      .catch((caught: unknown) => {
        if (caught instanceof ApiError && caught.status === 423) setLocked(true);
        else clearSession();
      })
      .finally(() => setCheckingSession(false));
  }, [token]);

  useEffect(() => {
    if (!token || locked) return;

    const refreshLicenceOnline = () => {
      revalidateLicence(token)
        .then((status) => {
          setLicenceBootstrap((current) => current ? {
            state: status.state,
            read_only: status.read_only,
            message: status.message,
            device_id: current.device_id,
            fingerprint_hint: current.fingerprint_hint,
            trial_ends_at: status.trial_ends_at,
          } : current);
        })
        .catch(() => {
          // Network or certificate failures leave the last known local state in place.
        });
    };

    refreshLicenceOnline();
    window.addEventListener("focus", refreshLicenceOnline);
    return () => window.removeEventListener("focus", refreshLicenceOnline);
  }, [token, locked]);

  useEffect(() => {
    if (!token || locked) return;

    const resetIdleTimer = () => {
      window.clearTimeout(idleTimer.current);
      idleTimer.current = window.setTimeout(() => setLocked(true), IDLE_MINUTES * 60 * 1000);
    };

    resetIdleTimer();
    const events: (keyof WindowEventMap)[] = ["mousemove", "mousedown", "keydown", "touchstart"];
    events.forEach((event) => window.addEventListener(event, resetIdleTimer, { passive: true }));

    return () => {
      window.clearTimeout(idleTimer.current);
      events.forEach((event) => window.removeEventListener(event, resetIdleTimer));
    };
  }, [token, locked]);

  const handleLogin = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const response = await login(username.trim(), password);
      sessionStorage.setItem(TOKEN_KEY, response.token);
      sessionStorage.setItem(USER_KEY, JSON.stringify(response.user));
      setToken(response.token);
      setUser(response.user);
      setPassword("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to connect to the local server");
    } finally {
      setSubmitting(false);
    }
  };

  const handleSetup = async (event: FormEvent) => {
    event.preventDefault();
    const problems: string[] = [];
    const name = setupName.trim();
    const normalized = username.trim().toLowerCase();
    if (!name) problems.push("Full name is required (1 to 100 characters).");
    else if (name.length > 100) problems.push("Full name must be 100 characters or fewer.");
    if (!/^[a-z0-9][a-z0-9._-]{2,49}$/.test(normalized)) {
      problems.push(
        "Username must be 3 to 50 characters. Use letters, digits, dot, dash or underscore. Start with a letter or digit.",
      );
    }
    if (password.length < 8) problems.push("Password must have at least 8 characters.");
    else if (password.length > 200) problems.push("Password must be 200 characters or fewer.");
    if (problems.length) { setError(problems.join(" ")); return; }
    setError("");
    setSubmitting(true);
    try {
      await setupOwner(username.trim(), setupName.trim(), password);
      setSetupMode(false);
      setPassword("");
      setSetupName("");
      setError("Owner account created. Sign in to continue.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to create the owner account");
    } finally {
      setSubmitting(false);
    }
  };

  const handleUnlock = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    setError("");
    setSubmitting(true);
    try {
      const currentUser = await unlock(token, password);
      setUser(currentUser);
      sessionStorage.setItem(USER_KEY, JSON.stringify(currentUser));
      setLocked(false);
      setPassword("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Unable to unlock the screen");
    } finally {
      setSubmitting(false);
    }
  };

  const handleLogout = async () => {
    if (token) {
      try {
        await logout(token);
      } catch {
        // Local logout still completes if the backend is unavailable.
      }
    }
    clearSession();
    setUsername("");
    setPassword("");
    setError("");
  };

  const handleChangePassword = async (event: FormEvent) => {
    event.preventDefault();
    if (!token) return;
    setPasswordError("");
    if (newPassword !== confirmPassword) {
      setPasswordError("New passwords do not match.");
      return;
    }
    setPasswordBusy(true);
    try {
      const updated = await changePassword(token, currentPassword, newPassword);
      setUser(updated);
      sessionStorage.setItem(USER_KEY, JSON.stringify(updated));
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setShowPasswordForm(false);
    } catch (caught) {
      setPasswordError(caught instanceof ApiError ? caught.detail : "Unable to change password");
    } finally {
      setPasswordBusy(false);
    }
  };

  if (checkingLicence) {
    return (
      <main className="grid min-h-screen place-items-center bg-[#f3f5f2] text-[#17362b]">
        <p className="text-sm font-semibold">Checking licence...</p>
      </main>
    );
  }

  const licenceNeedsActivation = licenceBootstrap !== null && !["active", "trial", "grace"].includes(licenceBootstrap.state);
  if (licenceNeedsActivation) {
    const handleLicenceActivate = async (event: FormEvent) => {
      event.preventDefault();
      setLicenceBusy(true);
      setError("");
      try {
        const status = await activateLicence(licenceKey.trim());
        setLicenceBootstrap({
          state: status.state,
          read_only: status.read_only,
          message: status.message,
          device_id: licenceBootstrap.device_id,
          fingerprint_hint: licenceBootstrap.fingerprint_hint,
          trial_ends_at: status.trial_ends_at,
        });
        setLicenceKey("");
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.detail : "Unable to activate licence");
      } finally {
        setLicenceBusy(false);
      }
    };

    return (
      <main className="grid min-h-screen place-items-center bg-[#17362b] px-6 font-[Aptos,sans-serif] text-[#17362b]">
        <section className="w-full max-w-lg border border-white/20 bg-[#fbfcfa] p-6 shadow-2xl sm:p-8">
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#76877f]">Medistore licence</p>
          <h1 className="mt-2 text-3xl font-semibold">Activate this computer</h1>
          <p className="mt-3 text-sm text-[#617068]">{licenceBootstrap.message}</p>
          {licenceBootstrap.device_id && <p className="mt-3 font-mono text-xs text-[#617068]">Device: {licenceBootstrap.device_id}</p>}
          {error && <p role="alert" className="mt-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
          <form onSubmit={handleLicenceActivate} className="mt-5">
            <label className="block text-sm font-semibold" htmlFor="licence-key">Activation key</label>
            <input id="licence-key" value={licenceKey} onChange={(event) => setLicenceKey(event.target.value)} required className="mt-2 h-12 w-full border border-[#bcc7c1] bg-white px-3 font-mono text-sm outline-none focus:border-[#1f7252]" />
            <button type="submit" disabled={licenceBusy || !licenceKey.trim()} className="mt-4 h-12 w-full bg-[#1f7252] text-sm font-bold text-white disabled:opacity-50">
              {licenceBusy ? "Activating..." : "Activate licence"}
            </button>
          </form>
          {licenceBootstrap.state === "trial_expired" ? null : licenceBootstrap.state === "not_activated" || licenceBootstrap.state === "trial_expired" ? null : (
            <button type="button" onClick={() => setLicenceBootstrap({ ...licenceBootstrap, state: "trial", read_only: false, message: "30-day trial is active." })} className="mt-3 h-10 w-full text-sm font-semibold text-[#617068]">
              Continue with 30-day trial
            </button>
          )}
        </section>
      </main>
    );
  }

  if (checkingSession) {
    return (
      <main className="grid min-h-screen place-items-center bg-[#f3f5f2] text-[#17362b]">
        <p className="text-sm font-semibold">Checking session...</p>
      </main>
    );
  }

  if (locked && token) {
    return (
      <main className="grid min-h-screen place-items-center bg-[#17362b] px-6 font-[Aptos,sans-serif] text-[#17362b]">
        <form onSubmit={handleUnlock} className="w-full max-w-sm border border-white/20 bg-[#fbfcfa] p-8 shadow-2xl">
          <div className="mb-7">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#76877f]">Medistore</p>
            <h1 className="mt-2 text-2xl font-semibold">Screen locked</h1>
            <p className="mt-1 text-sm text-[#617068]">Enter {user?.username ?? "your password"} to continue.</p>
          </div>
          <label className="block text-sm font-semibold" htmlFor="unlock-password">Password</label>
          <input
            id="unlock-password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoFocus
            autoComplete="current-password"
            className="mt-2 h-12 w-full border border-[#bcc7c1] bg-white px-3 outline-none focus:border-[#1f7252] focus:ring-2 focus:ring-[#1f7252]/15"
          />
          {error && <p role="alert" className="mt-3 text-sm font-semibold text-[#a33a32]">{error}</p>}
          <button type="submit" disabled={submitting || !password} className="mt-5 h-12 w-full bg-[#1f7252] text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">
            {submitting ? "Unlocking..." : "Unlock"}
          </button>
          <button type="button" onClick={handleLogout} className="mt-3 h-10 w-full text-sm font-semibold text-[#617068] hover:text-[#17362b]">
            Sign in as another user
          </button>
        </form>
      </main>
    );
  }

  if (token && user) {
    return (
      <main className="min-h-screen bg-[#f3f5f2] font-[Aptos,sans-serif] text-[#17362b]">
        <header className="flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-[#d9e0dc] bg-[#fbfcfa] px-4 py-2 sm:px-6">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">Medistore</p>
            <p className="text-sm font-semibold">Local pharmacy workspace</p>
          </div>
          <div className="flex w-full items-center gap-2 overflow-x-auto pb-1 [&>button]:shrink-0 [&>button]:whitespace-nowrap md:w-auto md:max-w-[68vw]">
            <button type="button" onClick={() => setActiveModule("home")} className={`h-10 px-3 text-sm font-bold ${activeModule === "home" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Home</button>
            <button type="button" onClick={() => setActiveModule("alerts")} className={`h-10 px-3 text-sm font-bold ${activeModule === "alerts" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Alerts</button>
            {user.permissions.includes("sales.bill") && <button type="button" onClick={() => setActiveModule("billing")} className={`h-10 px-3 text-sm font-bold ${activeModule === "billing" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Billing</button>}
            {user.permissions.includes("sales.bill") && <button type="button" onClick={() => setActiveModule("customers")} className={`h-10 px-3 text-sm font-bold ${activeModule === "customers" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Customers</button>}
            {user.permissions.includes("sales.bill") && <button type="button" onClick={() => setActiveModule("cash")} className={`h-10 px-3 text-sm font-bold ${activeModule === "cash" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Cash</button>}
            {user.permissions.includes("purchases.post") && <button type="button" onClick={() => setActiveModule("purchases")} className={`h-10 px-3 text-sm font-bold ${activeModule === "purchases" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Purchases</button>}
            {(user.permissions.includes("stock.adjust") || user.permissions.includes("catalogue.manage")) && <button type="button" onClick={() => setActiveModule("inventory")} className={`h-10 px-3 text-sm font-bold ${activeModule === "inventory" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Inventory</button>}
            {user.permissions.includes("catalogue.manage") && <button type="button" onClick={() => setActiveModule("catalogue")} className={`h-10 px-3 text-sm font-bold ${activeModule === "catalogue" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Catalogue</button>}
            <button type="button" onClick={() => setActiveModule("reports")} className={`h-10 px-3 text-sm font-bold ${activeModule === "reports" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Reports</button>
            {user.permissions.includes("admin.users_licence_restore") && <button type="button" onClick={() => setActiveModule("admin")} className={`h-10 px-3 text-sm font-bold ${activeModule === "admin" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Users</button>}
            {user.permissions.includes("admin.users_licence_restore") && <button type="button" onClick={() => setActiveModule("settings")} className={`h-10 px-3 text-sm font-bold ${activeModule === "settings" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Settings</button>}
            {user.permissions.includes("admin.users_licence_restore") && <button type="button" onClick={() => setActiveModule("configuration")} className={`h-10 px-3 text-sm font-bold ${activeModule === "configuration" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>Rates</button>}
            {user.permissions.includes("admin.users_licence_restore") && <button type="button" onClick={() => setActiveModule("system")} className={`h-10 px-3 text-sm font-bold ${activeModule === "system" ? "bg-[#1f7252] text-white" : "border border-[#bcc7c1] bg-white"}`}>System</button>}
            <div className="ml-2 min-w-max text-right">
              <p className="text-sm font-bold">{user.full_name}</p>
              <p className="text-xs text-[#617068]">{user.role}</p>
            </div>
            <button type="button" onClick={() => setShowPasswordForm((value) => !value)} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold hover:border-[#1f7252]">
              Change password
            </button>
            <button type="button" onClick={handleLogout} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold hover:border-[#1f7252]">
              Sign out
            </button>
          </div>
        </header>
        {licenceBootstrap?.read_only && (
          <div role="alert" className="border-b border-[#d6aaa4] bg-[#fff5f3] px-4 py-3 text-sm font-semibold text-[#7d3029] sm:px-6">
            {licenceBootstrap.message} Business changes are read-only. Open System {'>'} Licence and updates to activate or renew.
          </div>
        )}
        {showPasswordForm && (
          <section className="mx-auto max-w-md px-6 py-4">
            <form onSubmit={handleChangePassword} className="border border-[#d9e0dc] bg-white p-5">
              <h2 className="mb-4 font-bold">Change password</h2>
              {passwordError && <p role="alert" className="mb-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{passwordError}</p>}
              {user?.must_change_password && <p className="mb-4 text-sm font-semibold text-[#a33a32]">You must change your password before continuing.</p>}
              <label className="mb-3 block text-sm font-semibold">Current password<input type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
              <label className="mb-3 block text-sm font-semibold">New password<input type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required minLength={8} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
              <label className="mb-4 block text-sm font-semibold">Confirm new password<input type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required minLength={8} className="mt-2 h-10 w-full border border-[#bcc7c1] px-3" /></label>
              <div className="flex gap-2"><button type="submit" disabled={passwordBusy} className="h-10 bg-[#1f7252] px-4 text-sm font-bold text-white">Save</button><button type="button" onClick={() => setShowPasswordForm(false)} className="h-10 border border-[#bcc7c1] bg-white px-4 text-sm font-bold">Cancel</button></div>
            </form>
          </section>
        )}
        {activeModule === "system" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><System token={token} isAdmin={true} /></section>
        ) : activeModule === "alerts" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Alerts token={token} onNavigate={navigate} /></section>
        ) : activeModule === "reports" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Reports token={token} canViewCost={user.permissions.includes("reports.view_cost_and_profit")} onNavigate={navigate} /></section>
        ) : activeModule === "settings" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Settings token={token} isAdmin={true} /></section>
        ) : activeModule === "configuration" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Configuration token={token} isAdmin={true} /></section>
        ) : activeModule === "inventory" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Inventory token={token} onNavigate={navigate} /></section>
        ) : activeModule === "cash" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Cash token={token} /></section>
        ) : activeModule === "billing" ? (
          <section className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8"><Billing token={token} nav={navTarget?.module === "billing" ? navTarget : null} onNavigate={navigate} /></section>
        ) : activeModule === "customers" ? (
          <section className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8"><Customers token={token} nav={navTarget?.module === "customers" ? navTarget : null} onNavigate={navigate} /></section>
        ) : activeModule === "catalogue" ? (
          <section className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8"><Catalogue token={token} nav={navTarget?.module === "catalogue" ? navTarget : null} onNavigate={navigate} /></section>
        ) : activeModule === "purchases" ? (
          <section className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8"><Purchases token={token} nav={navTarget?.module === "purchases" ? navTarget : null} onNavigate={navigate} /></section>
        ) : activeModule === "admin" ? (
          <section className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8"><Admin token={token} /></section>
        ) : (
          <section className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#76877f]">{user.role}</p>
            <h1 className="mt-2 text-3xl font-semibold">Welcome, {user.full_name}</h1>
            <p className="mt-2 text-sm text-[#617068]">Choose a workspace to continue.</p>
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {([
                ["alerts", "Alerts", "Low stock, expiry and non-moving stock"],
                ["billing", "Billing", "Create sales and manage held bills"],
                ["customers", "Customers", "Profiles, credit and collections"],
                ["purchases", "Purchases", "Suppliers, inward stock and dues"],
                ["inventory", "Inventory", "Batches, counts and recall"],
                ["catalogue", "Catalogue", "Products, packs and compositions"],
                ["reports", "Reports", "Sales, stock and receivable summaries"],
              ] as const).map(([module, label, description]) => {
                const allowed = module === "alerts" || module === "reports"
                  ? true
                  : module === "billing" || module === "customers"
                    ? user.permissions.includes("sales.bill")
                    : module === "purchases"
                      ? user.permissions.includes("purchases.post")
                      : module === "inventory"
                        ? user.permissions.includes("stock.adjust") || user.permissions.includes("catalogue.manage")
                        : user.permissions.includes("catalogue.manage");
                return allowed ? (
                  <button type="button" key={module} onClick={() => setActiveModule(module)} className="min-h-28 border border-[#d9e0dc] bg-white p-5 text-left hover:border-[#1f7252]">
                    <span className="block text-lg font-bold">{label}</span>
                    <span className="mt-2 block text-sm text-[#617068]">{description}</span>
                  </button>
                ) : null;
              })}
            </div>
          </section>
        )}
      </main>
    );
  }

  return (
    <main className="grid min-h-screen grid-cols-1 bg-[#f3f5f2] font-[Aptos,sans-serif] text-[#17362b] md:grid-cols-[minmax(280px,42%)_1fr]">
      <section className="hidden flex-col justify-between bg-[#17362b] p-10 text-white md:flex">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#bdd0c7]">Medistore</p>
          <h1 className="mt-4 max-w-md text-4xl font-semibold leading-tight">The local counter, ready for work.</h1>
        </div>
        <p className="text-sm text-[#bdd0c7]">Fast billing. Controlled stock. Complete records.</p>
      </section>

      <section className="grid place-items-center px-6 py-10">
        {setupMode ? (
          <form onSubmit={handleSetup} noValidate className="w-full max-w-sm">
            <div className="mb-8">
              <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#76877f]">Medistore</p>
              <h2 className="mt-2 text-3xl font-semibold">Create owner account</h2>
              <p className="mt-2 text-sm text-[#617068]">This account is for the shop owner and is created only once.</p>
            </div>
            <label className="block text-sm font-semibold" htmlFor="setup-name">Full name</label>
            <input id="setup-name" value={setupName} onChange={(event) => setSetupName(event.target.value)} className="mt-2 h-12 w-full border border-[#bcc7c1] bg-white px-3 outline-none focus:border-[#1f7252]" />
            <label className="mt-5 block text-sm font-semibold" htmlFor="username">Username</label>
            <input id="username" value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" className="mt-2 h-12 w-full border border-[#bcc7c1] bg-white px-3 outline-none focus:border-[#1f7252]" />
            <label className="mt-5 block text-sm font-semibold" htmlFor="password">Password</label>
            <input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" className="mt-2 h-12 w-full border border-[#bcc7c1] bg-white px-3 outline-none focus:border-[#1f7252]" />
            <p className="mt-4 text-xs text-[#617068]">Full name: 1 to 100 characters. Username: 3 to 50 characters, letters, digits, dot, dash or underscore, start with a letter or digit. Password: at least 8 characters.</p>
            {error && <p role="alert" className="mt-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}
            <button type="submit" disabled={submitting} className="mt-6 h-12 w-full bg-[#1f7252] text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">{submitting ? "Creating account..." : "Create owner account"}</button>
            <button type="button" onClick={() => { setSetupMode(false); setError(""); }} className="mt-3 h-10 w-full text-sm font-semibold text-[#617068]">Back to sign in</button>
          </form>
        ) : (
        <form onSubmit={handleLogin} className="w-full max-w-sm">
          <div className="mb-8">
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#76877f] md:hidden">Medistore</p>
            <h2 className="mt-2 text-3xl font-semibold">Sign in</h2>
            <p className="mt-2 text-sm text-[#617068]">Use your shop account to continue.</p>
          </div>

          <label className="block text-sm font-semibold" htmlFor="username">Username</label>
          <input
            id="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoFocus
            className="mt-2 h-12 w-full border border-[#bcc7c7] bg-white px-3 outline-none focus:border-[#1f7252] focus:ring-2 focus:ring-[#1f7252]/15"
          />

          <label className="mt-5 block text-sm font-semibold" htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            className="mt-2 h-12 w-full border border-[#bcc7c7] bg-white px-3 outline-none focus:border-[#1f7252] focus:ring-2 focus:ring-[#1f7252]/15"
          />

          {error && <p role="alert" className="mt-4 border-l-4 border-[#a33a32] bg-[#fff5f3] px-3 py-2 text-sm font-semibold text-[#7d3029]">{error}</p>}

          <button type="submit" disabled={submitting || !username || !password} className="mt-6 h-12 w-full bg-[#1f7252] text-sm font-bold text-white disabled:cursor-not-allowed disabled:opacity-50">
            {submitting ? "Signing in..." : "Sign in"}
          </button>
          <button type="button" onClick={() => { setSetupMode(true); setError(""); }} className="mt-3 h-10 w-full text-sm font-semibold text-[#617068]">First-time setup</button>
        </form>
        )}
      </section>
    </main>
  );
}

export default App;
