const BASE = "/api/v1"

const NO_REFRESH_PATHS = new Set(["/auth/login", "/auth/register", "/auth/refresh", "/auth/logout"])

let refreshPromise: Promise<boolean> | null = null

async function tryRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      credentials: "include",
    })
      .then(res => res.ok)
      .catch(() => false)
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

function buildHeaders(options?: RequestInit): HeadersInit | undefined {
  if (options?.body instanceof FormData) {
    return options.headers
  }
  const headers = new Headers(options?.headers)
  if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json")
  }
  return headers
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const fetchInit: RequestInit = {
    ...options,
    headers: buildHeaders(options),
    credentials: "include",
  }

  let res = await fetch(`${BASE}${path}`, fetchInit)

  const cleanPath = path.split("?")[0]
  if (res.status === 401 && !NO_REFRESH_PATHS.has(cleanPath)) {
    const refreshed = await tryRefresh()
    if (refreshed) {
      res = await fetch(`${BASE}${path}`, fetchInit)
    }
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Network error" }))
    throw { status: res.status, ...err }
  }

  if (res.status === 204) return undefined as T
  return res.json()
}

export { BASE }
