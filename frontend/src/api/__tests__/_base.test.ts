import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch } from "../_base";

const originalFetch = global.fetch;

afterEach(() => {
  global.fetch = originalFetch;
  vi.restoreAllMocks();
});

describe("apiFetch", () => {
  it("parses JSON body on 2xx", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ hello: "world" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    ) as unknown as typeof fetch;
    const result = await apiFetch<{ hello: string }>("/anything");
    expect(result).toEqual({ hello: "world" });
  });

  it("throws ApiError on 4xx with parsed body", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "nope" }), { status: 404 }),
    ) as unknown as typeof fetch;
    await expect(apiFetch("/missing")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      body: { detail: "nope" },
    });
  });

  it("throws ApiError on 5xx even with non-JSON body", async () => {
    global.fetch = vi.fn().mockResolvedValue(
      new Response("upstream exploded", { status: 502 }),
    ) as unknown as typeof fetch;
    let caught: unknown;
    try {
      await apiFetch("/boom");
    } catch (err) {
      caught = err;
    }
    expect(caught).toBeInstanceOf(ApiError);
    expect((caught as ApiError).status).toBe(502);
    expect((caught as ApiError).body).toBe("upstream exploded");
  });
});
