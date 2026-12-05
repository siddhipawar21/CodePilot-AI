import { describe, it, expect } from "vitest";
import { API_BASE_URL, API_V1_URL } from "../lib/api";

describe("CodePilot AI Frontend API Client Configuration", () => {
  it("constructs default backend API endpoints cleanly", () => {
    expect(API_BASE_URL).toContain("http");
    expect(API_V1_URL).toBe(`${API_BASE_URL}/api/v1`);
  });
});
