"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CardSkeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { Page, PageHeader } from "@/components/page";
import { useProfile, useSaveProfile } from "@/lib/api/predictions";
import type { Profile } from "@/lib/api/types";
import { useT } from "@/i18n/client";
import { cn } from "@/lib/cn";
import { ErrorNote } from "@/features/reports/error-note";

const field =
  "min-h-12 w-full rounded-2xl border border-border bg-surface px-4 text-base placeholder:text-muted/70 focus:border-accent";

const EMPTY: Profile = {
  birth_year: null, sex: null, height_cm: null, weight_kg: null,
  waist_cm: null, smoker: null, diabetes: null, bp_medication: null,
  high_glucose_history: null, physical_activity: null,
  vegetables_daily: null, family_diabetes: null,
};

/** Segmented options; tapping the selected one clears back to unanswered. */
function Choice<T extends string | boolean>({
  label, hint, value, options, onChange,
}: {
  label: string;
  hint?: string;
  value: T | null;
  options: Array<{ label: string; value: T }>;
  onChange: (v: T | null) => void;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="font-semibold text-sm">{label}</span>
      {hint && <span className="text-xs text-muted -mt-1">{hint}</span>}
      <div className="flex flex-wrap gap-2" role="group" aria-label={label}>
        {options.map((o) => (
          <button
            key={String(o.value)}
            type="button"
            aria-pressed={value === o.value}
            onClick={() => onChange(value === o.value ? null : o.value)}
            className={cn(
              "min-h-11 rounded-full border px-4 text-sm font-semibold",
              value === o.value
                ? "bg-accent text-accent-fg border-accent"
                : "bg-surface border-border text-fg/80 hover:bg-surface-2",
            )}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

function NumberField({
  label, hint, value, onChange, min, max,
}: {
  label: string;
  hint?: string;
  value: number | null;
  onChange: (v: number | null) => void;
  min: number;
  max: number;
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="font-semibold text-sm">{label}</span>
      {hint && <span className="text-xs text-muted -mt-1">{hint}</span>}
      <input
        type="number"
        inputMode="decimal"
        step="any"
        min={min}
        max={max}
        className={field}
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
      />
    </label>
  );
}

export function ProfileForm() {
  const t = useT();
  const profile = useProfile();
  if (profile.isPending) {
    return (
      <Page width="reading" className="gap-4">
        <PageHeader title={t.profile.title} lead={t.profile.lead} />
        <SkeletonGroup className="flex flex-col gap-4">
          <CardSkeleton body="h-56" />
          <CardSkeleton body="h-96" />
        </SkeletonGroup>
      </Page>
    );
  }
  if (profile.error) return <ErrorNote error={profile.error} />;
  // the form owns its draft from here, seeded once with what is saved
  return <ProfileFields initial={{ ...EMPTY, ...profile.data }} />;
}

function ProfileFields({ initial }: { initial: Profile }) {
  const s = useT().profile;
  const save = useSaveProfile();
  const [form, setForm] = useState<Profile>(initial);
  const [saved, setSaved] = useState(false);

  function set<K extends keyof Profile>(key: K, value: Profile[K]) {
    setSaved(false);
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const { updated_at: _at, ...body } = form;
    await save.mutateAsync(body as Profile);
    setSaved(true);
  }

  const yesNo = (label: string, key: keyof Profile, hint?: string) => (
    <Choice
      label={label}
      hint={hint}
      value={form[key] as boolean | null}
      options={[
        { label: s.yes, value: true },
        { label: s.no, value: false },
      ]}
      onChange={(v) => set(key, v)}
    />
  );

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-3xl flex flex-col gap-4">
      <PageHeader title={s.title} lead={s.lead} />

      <Card className="p-5 flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <NumberField label={s.birthYear} value={form.birth_year} min={1900} max={2030}
            onChange={(v) => set("birth_year", v)} />
          <Choice
            label={s.sex}
            value={form.sex}
            options={[
              { label: s.male, value: "male" as const },
              { label: s.female, value: "female" as const },
            ]}
            onChange={(v) => set("sex", v)}
          />
          <NumberField label={s.heightCm} value={form.height_cm} min={50} max={260}
            onChange={(v) => set("height_cm", v)} />
          <NumberField label={s.weightKg} value={form.weight_kg} min={10} max={400}
            onChange={(v) => set("weight_kg", v)} />
          <NumberField label={s.waistCm} hint={s.waistHint} value={form.waist_cm} min={30} max={250}
            onChange={(v) => set("waist_cm", v)} />
        </div>
      </Card>

      <Card className="p-5 flex flex-col gap-4">
        {yesNo(s.smoker, "smoker")}
        {yesNo(s.diabetes, "diabetes")}
        {yesNo(s.bpMedication, "bp_medication")}
        {yesNo(s.highGlucose, "high_glucose_history", s.highGlucoseHint)}
        {yesNo(s.activity, "physical_activity")}
        {yesNo(s.vegetables, "vegetables_daily")}
        <Choice
          label={s.familyDiabetes}
          value={form.family_diabetes}
          options={[
            { label: s.familyNone, value: "none" as const },
            { label: s.familySecond, value: "second_degree" as const },
            { label: s.familyFirst, value: "first_degree" as const },
          ]}
          onChange={(v) => set("family_diabetes", v)}
        />
      </Card>

      {save.error && <ErrorNote error={save.error} />}
      {saved && <p className="text-accent-strong font-medium">{s.saved}</p>}

      <Button type="submit" size="lg" disabled={save.isPending}>
        {save.isPending ? s.saving : s.save}
      </Button>
    </form>
  );
}
