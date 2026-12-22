import type { ReactNode } from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Providers } from "@/components/Providers";
import HomePage from "@/app/page";
import LoginPage from "@/app/login/page";
import DashboardPage from "@/app/dashboard/page";
import { api } from "@/lib/api";

const pushMock = vi.fn();

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  usePathname: () => "/dashboard",
}));

describe("Dron-AI Frontend", () => {
  it("renders landing page and checks API health", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ status: "ok" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    render(
      <Providers>
        <HomePage />
      </Providers>
    );

    expect(screen.getByText(/Quantify your placement readiness/i)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("API Online")).toBeInTheDocument());
  });

  it("switches login/register tabs and submits credentials with cookies", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          user: {
            id: "u1",
            email: "student@dron.ai",
            college_id: null,
            is_active: true,
            is_verified: true,
            is_guest: false,
            roles: ["student"],
            profile: {
              full_name: "Student One",
              cohort_year: 2026,
              academic_branch: "CSE",
              target_career_slug: null,
              bio: null,
            },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(
      <Providers>
        <LoginPage />
      </Providers>
    );

    fireEvent.click(screen.getByRole("button", { name: "Register" }));
    expect(screen.getByText("Create student account")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Sign In" })[0]);
    fireEvent.change(screen.getByPlaceholderText("student@university.edu"), {
      target: { value: "student@dron.ai" },
    });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "StrongPassword123!" },
    });
    fireEvent.submit(screen.getAllByRole("button", { name: "Sign In" })[1].closest("form")!);

    await waitFor(() => expect(pushMock).toHaveBeenCalledWith("/dashboard"));
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/auth/login"),
      expect.objectContaining({ credentials: "include", method: "POST" })
    );
  });

  it("injects X-CSRF-Token cookie header on mutating API calls", async () => {
    document.cookie = "dron_csrf_token=test-csrf-123; path=/";
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ success: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await api.logout();
    const [, init] = fetchSpy.mock.calls[0];
    const headers = init?.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBe("test-csrf-123");
  });

  it("shows explicit sign-in prompt on 401 instead of mock fallback", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      Promise.resolve(
        new Response(JSON.stringify({ error: { message: "Authentication required" } }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        })
      )
    );

    render(
      <Providers>
        <DashboardPage />
      </Providers>
    );

    await waitFor(() => expect(screen.getByText("Sign in required")).toBeInTheDocument());
  });
});
