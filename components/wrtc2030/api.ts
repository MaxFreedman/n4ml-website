export const API_BASE = "/api/wrtc2030";

export async function apiJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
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
