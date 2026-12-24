"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  ShieldCheck,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import {
  ApiError,
  CITIES,
  COMMON_ALLERGENS,
  getMe,
  updateProfile,
  type DietType,
  type User,
} from "@/lib/api";

const DIET_OPTIONS: { value: DietType; label: string; hint: string }[] = [
  { value: "jain", label: "Jain", hint: "Jain-friendly veg only" },
  { value: "veg", label: "Vegetarian", hint: "No egg or meat" },
  { value: "eggetarian", label: "Eggetarian", hint: "Veg & egg dishes" },
  { value: "nonveg", label: "Non-Veg", hint: "All dishes allowed" },
];

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [city, setCity] = useState<string>("Bengaluru");
  const [address, setAddress] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [defaultBudget, setDefaultBudget] = useState("");

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const me = await getMe();
        if (cancelled) return;
        setUser(me);
        setFullName(me.full_name);
        setCity(me.city);
        setAddress(me.address);
        setDiet(me.diet);
        setAllergens(me.allergens ?? []);
        setDefaultBudget(
          me.default_budget !== null && me.default_budget !== undefined
            ? String(me.default_budget)
            : ""
        );
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) {
          router.replace("/login");
          return;
        }
        setError("Failed to load profile. Please try again.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [router]);

  function toggleAllergen(item: string) {
    setSuccess(null);
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  }

  async function handleSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    const parsedBudget =
      defaultBudget.trim() === "" ? null : Number(defaultBudget.trim());
    if (
      parsedBudget !== null &&
      (!Number.isFinite(parsedBudget) || parsedBudget < 0)
    ) {
      setError("Default budget must be a non-negative INR amount.");
      return;
    }

    setSaving(true);
    try {
      const updated = await updateProfile({
        full_name: fullName.trim(),
        city,
        address: address.trim(),
        diet,
        allergens,
        default_budget: parsedBudget !== null ? Math.round(parsedBudget) : null,
      });
      setUser(updated);
      setAllergens(updated.allergens ?? []);
      setDefaultBudget(
        updated.default_budget !== null && updated.default_budget !== undefined
          ? String(updated.default_budget)
          : ""
      );
      setSuccess(
        "Profile saved. Any pending order previews were invalidated so safety checks re-run."
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/login");
        return;
      }
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not save profile changes."
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--bg)]">
      <Navbar user={user} />

      <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="mb-6">
          <h1 className="text-2xl font-bold tracking-tight text-[var(--ink)]">
            Your Profile &amp; Safety Preferences
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-muted)]">
            Twiggy Genie enforces your diet, blocked allergens, and delivery
            address directly in backend code.
          </p>
        </div>

        {loading ? (
          <div className="card flex items-center justify-center gap-2 p-12 text-sm text-[var(--ink-muted)]">
            <Loader2 className="h-5 w-5 animate-spin text-[var(--brand)]" />
            Loading your profile...
          </div>
        ) : (
          <div className="card p-6 sm:p-8">
            <form onSubmit={handleSave} className="space-y-6">
              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-[var(--danger-soft)] px-4 py-3 text-sm text-[var(--danger)]"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {success && (
                <div
                  role="status"
                  className="flex items-start gap-2.5 rounded-xl border border-emerald-200 bg-[var(--safe-soft)] px-4 py-3 text-sm text-[var(--safe)]"
                >
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{success}</span>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="fullName"
                    className="mb-1.5 block text-sm font-medium"
                  >
                    Full name
                  </label>
                  <input
                    id="fullName"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => {
                      setFullName(e.target.value);
                      setSuccess(null);
                    }}
                    className="input-field"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-sm font-medium">
                    Email
                  </label>
                  <input
                    type="email"
                    disabled
                    value={user?.email ?? ""}
                    className="input-field bg-stone-50 text-[var(--ink-muted)] cursor-not-allowed"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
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
                    onChange={(e) => {
                      setCity(e.target.value);
                      setSuccess(null);
                    }}
                    className="input-field"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="budget"
                    className="mb-1.5 block text-sm font-medium"
                  >
                    Default order budget (₹)
                  </label>
                  <input
                    id="budget"
                    type="number"
                    min={0}
                    step={10}
                    placeholder="No budget limit"
                    value={defaultBudget}
                    onChange={(e) => {
                      setDefaultBudget(e.target.value);
                      setSuccess(null);
                    }}
                    className="input-field"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="address"
                  className="mb-1.5 block text-sm font-medium"
                >
                  Delivery address
                </label>
                <textarea
                  id="address"
                  required
                  rows={2}
                  value={address}
                  onChange={(e) => {
                    setAddress(e.target.value);
                    setSuccess(null);
                  }}
                  className="input-field resize-none"
                />
                <p className="mt-1 flex items-center gap-1.5 text-xs text-[var(--ink-muted)]">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                  Orders always use this saved profile address; restaurant text
                  can never override it.
                </p>
              </div>

              <div>
                <span className="mb-2 block text-sm font-medium">
                  Dietary preference
                </span>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                  {DIET_OPTIONS.map((opt) => {
                    const selected = diet === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => {
                          setDiet(opt.value);
                          setSuccess(null);
                        }}
                        className={`rounded-xl border p-3 text-left transition-all ${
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
                  Allergens to block
                </span>
                <div className="flex flex-wrap gap-2">
                  {COMMON_ALLERGENS.map((item) => {
                    const active = allergens.includes(item);
                    return (
                      <button
                        key={item}
                        type="button"
                        onClick={() => toggleAllergen(item)}
                        className={`rounded-full border px-3.5 py-1.5 text-xs font-medium capitalize transition-colors ${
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

              <div className="flex items-center justify-end gap-3 border-t border-[var(--border)] pt-5">
                <button
                  type="submit"
                  disabled={saving}
                  className="btn-primary inline-flex items-center gap-2 px-6 py-2.5 text-sm"
                >
                  {saving && <Loader2 className="h-4 w-4 animate-spin" />}
                  {saving ? "Saving changes..." : "Save changes"}
                </button>
              </div>
            </form>
          </div>
        )}
      </main>
    </div>
  );
}
