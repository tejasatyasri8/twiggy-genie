"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AlertCircle, Eye, EyeOff, UtensilsCrossed } from "lucide-react";
import {
  ApiError,
  CITIES,
  COMMON_ALLERGENS,
  signup,
  type DietType,
} from "@/lib/api";

const DIET_OPTIONS: { value: DietType; label: string; hint: string }[] = [
  { value: "jain", label: "Jain", hint: "Jain-friendly veg only" },
  { value: "veg", label: "Vegetarian", hint: "No egg or meat" },
  { value: "eggetarian", label: "Eggetarian", hint: "Veg & egg dishes" },
  { value: "nonveg", label: "Non-Veg", hint: "All dishes allowed" },
];

export default function SignupPage() {
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function toggleAllergen(item: string) {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);

    const parsedBudget =
      defaultBudget.trim() === "" ? null : Number(defaultBudget.trim());
    if (
      parsedBudget !== null &&
      (!Number.isFinite(parsedBudget) || parsedBudget < 0)
    ) {
      setError("Default budget must be a non-negative INR amount.");
      return;
    }

    setSubmitting(true);
    try {
      await signup({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        city,
        address: address.trim(),
        diet,
        allergens,
        default_budget: parsedBudget !== null ? Math.round(parsedBudget) : null,
      });
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Something went wrong while creating your account."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-xl">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--brand)] text-white shadow-sm">
            <UtensilsCrossed className="h-6 w-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-[var(--ink)]">
            Create your Twiggy Genie profile
          </h1>
          <p className="mt-1.5 text-sm text-[var(--ink-muted)]">
            Your diet, allergens, and delivery address are enforced at code
            level on every order.
          </p>
        </div>

        <div className="card p-6 sm:p-8">
          <form onSubmit={handleSubmit} className="space-y-5">
            {error && (
              <div
                role="alert"
                className="flex items-start gap-2.5 overflow-hidden rounded-xl border border-red-200 bg-[var(--danger-soft)] px-3.5 py-3 text-sm text-[var(--danger)]"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span className="min-w-0 break-words">{error}</span>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="fullName"
                  className="mb-1.5 block text-sm font-medium"
                >
                  Full name <span className="font-normal text-[var(--ink-muted)]">(optional)</span>
                </label>
                <input
                  id="fullName"
                  type="text"
                  placeholder="Aarav Mehta"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="email"
                  className="mb-1.5 block text-sm font-medium"
                >
                  Email address
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="aarav@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="input-field"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="password"
                  className="mb-1.5 block text-sm font-medium"
                >
                  Password
                </label>
                <div className="relative">
                  <input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    required
                    minLength={6}
                    autoComplete="new-password"
                    placeholder="At least 6 characters"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="input-field pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                    className="absolute inset-y-0 right-0 flex items-center pr-3 text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor="city"
                  className="mb-1.5 block text-sm font-medium"
                >
                  City
                </label>
                <select
                  id="city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="input-field"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label
                htmlFor="address"
                className="mb-1.5 block text-sm font-medium"
              >
                Delivery address{" "}
                <span className="font-normal text-[var(--ink-muted)]">
                  (optional — defaults to city center)
                </span>
              </label>
              <textarea
                id="address"
                rows={2}
                placeholder="Flat 402, Indiranagar 100ft Rd, Bengaluru"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                className="input-field resize-none"
              />
            </div>

            <div>
              <span className="mb-2 block text-sm font-medium">
                Dietary preference{" "}
                <span className="font-normal text-[var(--ink-muted)]">(optional)</span>
              </span>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                {DIET_OPTIONS.map((opt) => {
                  const selected = diet === opt.value;
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      onClick={() => setDiet(opt.value)}
                      className={`rounded-xl border p-2.5 text-left transition-all ${
                        selected
                          ? "border-[var(--brand)] bg-[var(--brand-soft)] ring-1 ring-[var(--brand)]"
                          : "border-[var(--border)] bg-white hover:border-stone-300"
                      }`}
                    >
                      <div className="text-sm font-semibold text-[var(--ink)]">
                        {opt.label}
                      </div>
                      <div className="mt-0.5 text-[11px] leading-tight text-[var(--ink-muted)]">
                        {opt.hint}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <span className="mb-2 block text-sm font-medium">
                Allergens to strictly block{" "}
                <span className="font-normal text-[var(--ink-muted)]">(optional)</span>
              </span>
              <div className="flex flex-wrap gap-2">
                {COMMON_ALLERGENS.map((item) => {
                  const active = allergens.includes(item);
                  return (
                    <button
                      key={item}
                      type="button"
                      onClick={() => toggleAllergen(item)}
                      className={`rounded-full border px-3 py-1.5 text-xs font-medium capitalize transition-colors ${
                        active
                          ? "border-red-300 bg-red-50 text-red-700"
                          : "border-[var(--border)] bg-white text-[var(--ink-muted)] hover:border-stone-300"
                      }`}
                    >
                      {item.replace("_", " ")}
                    </button>
                  );
                })}
              </div>
            </div>

            <div>
              <label
                htmlFor="budget"
                className="mb-1.5 block text-sm font-medium"
              >
                Default order budget (₹, optional)
              </label>
              <input
                id="budget"
                type="number"
                min={0}
                step={10}
                placeholder="e.g., 500"
                value={defaultBudget}
                onChange={(e) => setDefaultBudget(e.target.value)}
                className="input-field"
              />
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                Genie flags a gentle warning when an order exceeds your default
                budget.
              </p>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="btn-primary w-full py-2.5 text-sm"
            >
              {submitting ? "Creating account..." : "Create account"}
            </button>
          </form>
        </div>

        <p className="mt-6 text-center text-sm text-[var(--ink-muted)]">
          Already have an account?{" "}
          <Link
            href="/login"
            className="font-semibold text-[var(--brand)] hover:underline"
          >
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
