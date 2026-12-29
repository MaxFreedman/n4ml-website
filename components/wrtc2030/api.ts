export const API_BASE = "/api/wrtc2030";

export async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (typeof window !== "undefined" && ["localhost", "127.0.0.1"].includes(window.location.hostname)) {
    const token = window.sessionStorage.getItem("wrtc-admin-token");
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });
  const payload = await response.json().catch(() => {
    if (response.ok) throw new Error("The server sent an incomplete reply. Try again.");
    return {};
  });
  if (!response.ok) {
    throw new Error((payload as { error?: string }).error || `Request failed (HTTP ${response.status})`);
  }
  return payload as T;
}
