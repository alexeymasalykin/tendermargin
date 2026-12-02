import { describe, it, expect, vi, beforeEach } from "vitest"
import { request } from "@/lib/api/client"

describe("API client", () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it("retries once after refreshing token on 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Expired" }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "u1" }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }))

    vi.stubGlobal("fetch", fetchMock)

    const data = await request<{ ok: boolean }>("/projects")
    expect(data).toEqual({ ok: true })
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/auth/refresh")
  })

  it("does not trigger refresh for /auth/login 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Bad creds" }), { status: 401 }))

    vi.stubGlobal("fetch", fetchMock)

    await expect(request("/auth/login", { method: "POST" })).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("does not set Content-Type: application/json for FormData body", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ upload_id: "1" }), { status: 200 }))

    vi.stubGlobal("fetch", fetchMock)

    const fd = new FormData()
    fd.append("file", new Blob(["abc"]), "test.xlsx")
    await request("/projects/1/smeta/upload", { method: "POST", body: fd })

    const headers = fetchMock.mock.calls[0][1]?.headers as Record<string, string> | undefined
    expect(headers?.["Content-Type"]).toBeUndefined()
  })

  it("deduplicates concurrent refresh calls on parallel 401s", async () => {
    let callCount = 0
    const fetchMock = vi.fn(async (url: string) => {
      if (url === "/api/v1/auth/refresh") {
        return new Response(JSON.stringify({ id: "u1" }), { status: 200 })
      }
      callCount += 1
      if (callCount <= 2) {
        return new Response(JSON.stringify({ detail: "Expired" }), { status: 401 })
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 })
    })

    vi.stubGlobal("fetch", fetchMock)

    const [a, b] = await Promise.all([request("/projects"), request("/projects")])
    expect(a).toEqual({ ok: true })
    expect(b).toEqual({ ok: true })

    const refreshCalls = fetchMock.mock.calls.filter(c => c[0] === "/api/v1/auth/refresh")
    expect(refreshCalls).toHaveLength(1)
  })

  it("throws 401 without retrying when refresh fails", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Expired" }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Invalid refresh" }), { status: 401 }))

    vi.stubGlobal("fetch", fetchMock)

    await expect(request("/projects")).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it("does not loop infinitely if retried request still returns 401", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Expired" }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "u1" }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: "Still denied" }), { status: 401 }))

    vi.stubGlobal("fetch", fetchMock)

    await expect(request("/projects")).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })
})
