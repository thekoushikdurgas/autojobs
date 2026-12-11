import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch, clearApiCache } from "./api";

describe("apiFetch", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    clearApiCache();
  });

  it("preserves backend detail message on 401 responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Invalid username or password" }), {
          status: 401,
          headers: { "content-type": "application/json" },
        })
      )
    );

    await expect(
      apiFetch("/api/v1/auth/login", { method: "POST", body: "{}" })
    ).rejects.toMatchObject({
      status: 401,
      message: "Invalid username or password",
    } satisfies Partial<ApiError>);
  });

  it("dedupes concurrent identical GETs through one network call", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "content-type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const [a, b] = await Promise.all([
      apiFetch<{ ok: boolean }>("/api/v1/auth/me"),
      apiFetch<{ ok: boolean }>("/api/v1/auth/me"),
    ]);

    expect(a).toEqual({ ok: true });
    expect(b).toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
