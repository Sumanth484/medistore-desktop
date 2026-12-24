export type ApiRecord = Record<string, unknown>;

export class ApiError extends Error {
  readonly detail: string;

  constructor(public status: number, message: string) {
    super(message);
    this.detail = message;
  }
}

const TOKEN_KEY = "medistore.licensing.adminToken";

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError(0, "Unable to connect to the licensing server");
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null) as ApiRecord | null;
    const detail = typeof body?.detail === "string" ? body.detail : "Request failed";
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function login(username: string, password: string) {
  return api<{ token: string; expires_at: string; admin: ApiRecord }>("/api/v1/admin/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function logout() {
  return api<{ ok: boolean }>("/api/v1/admin/auth/logout", { method: "POST" });
}
