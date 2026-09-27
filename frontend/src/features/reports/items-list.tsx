"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, BookOpen, Check, Pencil, Plus, RotateCcw, UserPen, X } from "lucide-react";
import { Badge, type Tone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useLocale, useT } from "@/i18n/client";
import type { Dictionary } from "@/i18n/dictionaries";
import { ApiError } from "@/lib/api/client";
import { implausibleCheck, useAddItem, useConfirmPage, usePageImage, useReviewItem } from "@/lib/api/reports";
import type { Check as ValueCheck, Item, Page, PageItems, ReviewAction, ReviewStatus } from "@/lib/api/types";
import { confidenceLevel, printedRange, rangeStatus } from "@/lib/format";
import { cn } from "@/lib/cn";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "./error-note";
import { ExplanationPanel } from "@/features/glossary/explanation-panel";

const statusTone: Record<ReviewStatus, Tone> = {
  unreviewed: "warn",
  confirmed: "sage",
  corrected: "info",
  rejected: "neutral",
};

type Draft = { name: string; value: string; unit: string; ref_low: string; ref_high: string };

/** Why a value cannot be real as it reads, in the reader's language. */
export function checkMessage(check: ValueCheck, t: Dictionary, locale: string): string {
  if (check.problem === "range_reversed") return t.review.check.reversed;
  if (check.low == null || check.high == null) return t.review.check.impossiblePair;
  const n = new Intl.NumberFormat(locale === "en" ? "en-IN" : `${locale}-IN`, { maximumFractionDigits: 2 });
  return t.review.check.impossible(n.format(check.low), n.format(check.high), check.unit ?? "");
}

/** A decision the API refused because the value cannot be real: shown with
 * the reason and a way to keep it as printed anyway (or fix it). */
type Pending = { action: ReviewAction; draft?: Draft; check: ValueCheck };

function SourceLine({ page }: { page: PageItems }) {
  const t = useT();
  const text = page.engine === "pdftext" ? t.detail.source.pdftext : t.detail.source.ai(page.model_id);
  return (
    <p className="text-sm text-muted">
      {text}
      {page.cached && ` · ${t.detail.source.cached}`}
    </p>
  );
}

/** The page image cropped to one value's evidence box (with a little
 * margin), so the value is checked against the actual pixels, not memory.
 * Fixed height; a wide row scrolls sideways instead of shrinking unreadably. */
function EvidenceCrop({ reportId, page, box }: { reportId: string; page: Page; box: NonNullable<Item["box"]> }) {
  const t = useT();
  const image = usePageImage(reportId, page.page_index, page.width != null);
  if (!image.data || !page.width || !page.height) return null;
  const pad = 12;
  const x0 = Math.max(0, box[0] - pad);
  const y0 = Math.max(0, box[1] - pad);
  const x1 = Math.min(1000, box[2] + pad);
  const y1 = Math.min(1000, box[3] + pad);
  const w = (x1 - x0) / 1000;
  const h = (y1 - y0) / 1000;
  if (w <= 0 || h <= 0) return null;
  const ratio = (w * page.width) / (h * page.height);
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-white" data-testid="evidence-crop">
      <div className="relative overflow-hidden" style={{ height: "3.5rem", width: `calc(3.5rem * ${ratio.toFixed(3)})` }}>
        {/* eslint-disable-next-line @next/next/no-img-element -- object URL from an authenticated fetch */}
        <img
          src={image.data}
          alt={t.review.form.evidence}
          className="absolute max-w-none"
          style={{
            width: `${100 / w}%`,
            height: `${100 / h}%`,
            left: `${(-(x0 / 1000) / w) * 100}%`,
            top: `${(-(y0 / 1000) / h) * 100}%`,
          }}
        />
      </div>
    </div>
  );
}

function ReviewForm({
  item,
  pending,
  onSave,
  onCancel,
}: {
  item: Item;
  pending: boolean;
  onSave: (draft: Draft) => void;
  onCancel: () => void;
}) {
  const t = useT();
  const f = t.review.form;
  const r = item.review;
  const [draft, setDraft] = useState<Draft>({
    name: r.name ?? item.name,
    value: r.value ?? "",
    unit: r.unit ?? "",
    ref_low: r.ref_low ?? "",
    ref_high: r.ref_high ?? "",
  });
  const [problem, setProblem] = useState<string | null>(null);
  const field = "min-h-11 w-full rounded-xl border border-border bg-surface px-3 text-base font-normal focus:border-accent";

  const input = (key: keyof Draft, label: string, wide = false) => (
    <label className={cn("flex flex-col gap-1 text-xs font-semibold text-fg/80", wide && "col-span-2")}>
      {label}
      <input
        name={key}
        autoComplete="off"
        className={field}
        value={draft[key]}
        onChange={(e) => setDraft((d) => ({ ...d, [key]: e.target.value }))}
      />
    </label>
  );

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.name.trim()) return setProblem(f.nameRequired);
    setProblem(null);
    onSave(draft);
  }

  return (
    <form onSubmit={submit} className="mt-3 flex flex-col gap-3" data-testid="review-form">
      <div className="grid grid-cols-2 gap-2">
        {input("name", f.name, true)}
        {input("value", f.value)}
        {input("unit", f.unit)}
        {input("ref_low", f.refLow)}
        {input("ref_high", f.refHigh)}
      </div>
      {problem && (
        <p role="alert" className="text-sm font-medium text-bad">
          {problem}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={pending} className="min-h-11 px-4 text-sm">
          {f.save}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel} disabled={pending} className="min-h-11 px-4 text-sm">
          {f.cancel}
        </Button>
      </div>
    </form>
  );
}

function ItemRow({
  reportId,
  page,
  item,
  active,
  onActivate,
}: {
  reportId: string;
  page: Page;
  item: Item;
  active: boolean;
  onActivate: (i: number | null) => void;
}) {
  const t = useT();
  const locale = useLocale();
  const review = useReviewItem(reportId);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [explain, setExplain] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [active]);

  const r = item.review;
  const status = r.status;
  const rejected = status === "rejected";
  const range = rangeStatus(r);
  const printed = printedRange(r, t);
  const conf = confidenceLevel(item.confidence);
  const original = `${item.value ?? "—"}${item.unit ? ` ${item.unit}` : ""}`;
  const stale = review.error instanceof ApiError && review.error.status === 409;
  const check = rejected ? null : r.check;
  const flagged = check != null && !r.kept_unusual;

  async function decide(action: ReviewAction, draft?: Draft, keep = false) {
    try {
      await review.mutateAsync({ itemId: item.id, action, ...draft, ...(keep ? { keep_unusual: true } : {}) });
      setEditing(false);
      setPending(null);
    } catch (e) {
      // a value that cannot be real: ask, instead of showing an error
      const refused = implausibleCheck(e);
      if (refused) setPending({ action, draft, check: refused });
    }
  }

  function confirmValue() {
    // known to be flagged already - ask straight away, no round trip
    if (flagged && check) setPending({ action: "confirmed", check });
    else decide("confirmed");
  }

  const small = "min-h-11 px-4 text-sm";
  return (
    <li
      ref={ref}
      onMouseEnter={() => onActivate(item.item_index)}
      onMouseLeave={() => onActivate(null)}
      className={cn(
        "rounded-2xl border px-4 py-3 transition-colors",
        active ? "border-accent bg-accent-soft/50" : "border-transparent bg-surface-2/60",
      )}
      data-testid="item-row"
      data-review={status}
    >
      {/* tapping the value shows it on the page (and its crop here) */}
      <button
        type="button"
        onClick={() => {
          setOpen((o) => !o);
          onActivate(active ? null : item.item_index);
        }}
        aria-expanded={open}
        className="w-full text-left flex items-baseline justify-between gap-3 rounded-lg"
      >
        <span className={cn("font-semibold leading-snug", rejected && "line-through text-muted")}>{r.name ?? item.name}</span>
        <span className="text-right whitespace-nowrap">
          <span className={cn("text-xl font-bold tabular-nums", rejected && "line-through text-muted")}>{r.value ?? "—"}</span>
          {r.unit && <span className="ml-1 text-sm text-muted">{r.unit}</span>}
        </span>
      </button>
      {status === "corrected" && <p className="mt-0.5 text-xs text-muted">{t.review.readAs(original)}</p>}

      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
        {printed ? (
          <span className="text-muted">
            {t.detail.rangeLabel}: {printed}
          </span>
        ) : (
          <span className="text-muted">{t.detail.range.none}</span>
        )}
        {item.added_by_user && (
          <Badge tone="info" data-testid="added-badge">
            <UserPen className="size-3.5" aria-hidden /> {t.review.add.badge}
          </Badge>
        )}
        {flagged && (
          <Badge tone="bad" data-testid="check-badge">
            <AlertTriangle className="size-3.5" aria-hidden /> {t.review.check.badge}
          </Badge>
        )}
        {!rejected &&
          !check &&
          (range === "low" || range === "high" ? (
            <Badge tone="warn">{t.detail.range[range]}</Badge>
          ) : range === "in" ? (
            <Badge tone="sage">{t.detail.range.in}</Badge>
          ) : null)}
        {status === "unreviewed" && conf !== "high" && (
          <Badge tone={conf === "low" ? "bad" : "warn"}>{t.detail.confidence[conf]}</Badge>
        )}
        <Badge tone={statusTone[status]}>
          {status !== "unreviewed" && <Check className="size-3.5" aria-hidden />}
          {t.review.status[status]}
        </Badge>
      </div>
      {rejected && <p className="mt-1 text-xs text-muted">{t.review.rejectedNote}</p>}
      {check && flagged && !pending && (
        <p className="mt-1.5 text-sm text-bad" data-testid="check-message">
          {checkMessage(check, t, locale)}
        </p>
      )}
      {check && r.kept_unusual && (
        <p className="mt-1 text-xs text-muted" data-testid="check-kept">
          {check.problem === "impossible" ? t.review.check.kept : t.review.check.keptRange}
        </p>
      )}

      {/* plain-language explanation: the glossary entry for the checked
          name's LOINC code; the interpretation only once the value is checked */}
      {item.loinc_code && (
        <button
          type="button"
          onClick={() => setExplain((v) => !v)}
          aria-expanded={explain}
          className="-ml-3 mt-1 inline-flex min-h-11 items-center gap-1.5 rounded-full px-3 text-sm font-semibold text-accent-strong hover:bg-surface-2"
          data-testid="explain-toggle"
        >
          <BookOpen className="size-4" aria-hidden /> {explain ? t.explain.close : t.explain.open}
        </button>
      )}
      {explain && item.loinc_code && <ExplanationPanel reportId={reportId} item={item} />}

      {(open || editing) && (
        <div className="mt-3">
          {item.box ? (
            <>
              <p className="mb-1 text-xs font-semibold text-fg/80">{t.review.form.evidence}</p>
              <EvidenceCrop reportId={reportId} page={page} box={item.box} />
            </>
          ) : (
            <p className="text-xs text-muted">{t.review.add.noEvidence}</p>
          )}
        </div>
      )}

      {pending && (
        <div role="alert" className="mt-3 flex flex-col gap-2 rounded-2xl bg-bad-soft px-4 py-3" data-testid="check-ask">
          <p className="text-sm font-semibold text-bad">{t.review.check.ask}</p>
          <p className="text-sm text-fg/90">{checkMessage(pending.check, t, locale)}</p>
          <div className="flex flex-wrap gap-2">
            {!editing && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  setPending(null);
                  setOpen(true);
                  setEditing(true);
                }}
                disabled={review.isPending}
                className={small}
              >
                <Pencil className="size-4" aria-hidden /> {t.review.edit}
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              onClick={() => decide(pending.action, pending.draft, true)}
              disabled={review.isPending}
              className={small}
              data-testid="check-keep"
            >
              {t.review.check.keep}
            </Button>
          </div>
        </div>
      )}

      {editing ? (
        <ReviewForm
          item={item}
          pending={review.isPending}
          onSave={(draft) => decide("corrected", draft)}
          onCancel={() => {
            setEditing(false);
            setPending(null);
          }}
        />
      ) : (
        <div className="mt-2 flex flex-wrap gap-2">
          {status === "unreviewed" ? (
            <>
              <Button type="button" variant="secondary" onClick={confirmValue} disabled={review.isPending} className={small}>
                <Check className="size-4" aria-hidden /> {t.review.confirm}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setEditing(true)} disabled={review.isPending} className={small}>
                <Pencil className="size-4" aria-hidden /> {t.review.edit}
              </Button>
              <Button type="button" variant="ghost" onClick={() => decide("rejected")} disabled={review.isPending} className={small}>
                <X className="size-4" aria-hidden /> {t.review.reject}
              </Button>
            </>
          ) : (
            <>
              {!rejected && (
                <Button type="button" variant="ghost" onClick={() => setEditing(true)} disabled={review.isPending} className={small}>
                  <Pencil className="size-4" aria-hidden /> {t.review.edit}
                </Button>
              )}
              <Button type="button" variant="ghost" onClick={() => decide("reset")} disabled={review.isPending} className={small}>
                <RotateCcw className="size-4" aria-hidden /> {t.review.undo}
              </Button>
            </>
          )}
        </div>
      )}
      {review.error != null && !implausibleCheck(review.error) && (
        <div className="mt-2">
          {stale ? (
            <p role="alert" className="rounded-2xl bg-warn-soft text-warn px-4 py-3 text-sm font-medium">
              {t.review.stale}
            </p>
          ) : (
            <ErrorNote error={review.error} />
          )}
        </div>
      )}
    </li>
  );
}

/** "Add a value the reader missed": the same fields as a correction. The
 * value is saved as checked; one that cannot be real asks first, like a
 * correction does. */
function AddValue({ reportId, pageIndex }: { reportId: string; pageIndex: number }) {
  const t = useT();
  const locale = useLocale();
  const f = t.review.form;
  const add = useAddItem(reportId, pageIndex);
  const empty: Draft = { name: "", value: "", unit: "", ref_low: "", ref_high: "" };
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>(empty);
  const [problem, setProblem] = useState<string | null>(null);
  const [refused, setRefused] = useState<ValueCheck | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const field = "min-h-11 w-full rounded-xl border border-border bg-surface px-3 text-base font-normal focus:border-accent";

  async function save(keep = false) {
    if (!draft.name.trim()) return setProblem(f.nameRequired);
    if (!draft.value.trim()) return setProblem(t.review.add.valueRequired);
    setProblem(null);
    try {
      const item = await add.mutateAsync({ ...draft, ...(keep ? { keep_unusual: true } : {}) });
      setDone(item.name);
      setDraft(empty);
      setRefused(null);
      setOpen(false);
    } catch (e) {
      const check = implausibleCheck(e);
      if (check) setRefused(check);
    }
  }

  if (!open) {
    return (
      <div className="flex flex-col gap-1">
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setOpen(true);
            setDone(null);
          }}
          className="min-h-11 px-3 text-sm self-start"
          data-testid="add-value"
        >
          <Plus className="size-4" aria-hidden /> {t.review.add.open}
        </Button>
        {done && (
          <p role="status" className="text-xs font-medium text-accent-strong" data-testid="add-done">
            {t.review.add.done(done)}
          </p>
        )}
      </div>
    );
  }
  const input = (key: keyof Draft, label: string, wide = false) => (
    <label className={cn("flex flex-col gap-1 text-xs font-semibold text-fg/80", wide && "col-span-2")}>
      {label}
      <input
        name={key}
        autoComplete="off"
        className={field}
        value={draft[key]}
        onChange={(e) => {
          setDraft((d) => ({ ...d, [key]: e.target.value }));
          setRefused(null);
        }}
      />
    </label>
  );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
      className="flex flex-col gap-3 rounded-2xl border border-border bg-surface-2/60 px-4 py-3"
      data-testid="add-form"
    >
      <div>
        <p className="font-semibold">{t.review.add.title}</p>
        <p className="text-xs text-muted">{t.review.add.lead}</p>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {input("name", f.name, true)}
        {input("value", f.value)}
        {input("unit", f.unit)}
        {input("ref_low", f.refLow)}
        {input("ref_high", f.refHigh)}
      </div>
      {problem && (
        <p role="alert" className="text-sm font-medium text-bad">
          {problem}
        </p>
      )}
      {refused && (
        <div role="alert" className="flex flex-col gap-2 rounded-2xl bg-bad-soft px-4 py-3" data-testid="check-ask">
          <p className="text-sm font-semibold text-bad">{t.review.check.ask}</p>
          <p className="text-sm text-fg/90">{checkMessage(refused, t, locale)}</p>
          <Button
            type="button"
            variant="ghost"
            onClick={() => save(true)}
            disabled={add.isPending}
            className="min-h-11 px-4 text-sm self-start"
            data-testid="check-keep"
          >
            {t.review.check.keep}
          </Button>
        </div>
      )}
      {add.error != null && !implausibleCheck(add.error) && <ErrorNote error={add.error} />}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={add.isPending} className="min-h-11 px-4 text-sm">
          {t.review.add.save}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setOpen(false);
            setDraft(empty);
            setProblem(null);
            setRefused(null);
            add.reset();
          }}
          disabled={add.isPending}
          className="min-h-11 px-4 text-sm"
        >
          {f.cancel}
        </Button>
      </div>
    </form>
  );
}

/** The verify-and-correct list for one page: every value with its verdict,
 * a progress bar, and "confirm the rest" for values already compared. */
export function ItemsList({
  reportId,
  pageInfo,
  page,
  activeIndex,
  onActivate,
}: {
  reportId: string;
  pageInfo: Page;
  page: PageItems;
  activeIndex: number | null;
  onActivate: (i: number | null) => void;
}) {
  const t = useT();
  const list = useReveal<HTMLUListElement>(page.page_id + page.extracted_at);
  const confirmAll = useConfirmPage(reportId);
  const [confirmed, setConfirmed] = useState<{ confirmed: number; needs_look: number } | null>(null);
  const total = page.items.length;
  const checked = page.items.filter((i) => i.review.status !== "unreviewed").length;
  const remaining = total - checked;

  async function confirmRest() {
    try {
      const res = await confirmAll.mutateAsync(page.page_index);
      setConfirmed(res);
    } catch {
      /* confirmAll.error renders below */
    }
  }

  return (
    <section className="flex flex-col gap-3" aria-label={t.detail.values}>
      <div>
        <h2 className="text-lg font-bold">
          {t.detail.values} <span className="text-muted font-normal">({total})</span>
        </h2>
        <SourceLine page={page} />
      </div>
      {total === 0 ? (
        <>
          <p className="text-muted">{t.detail.noItems}</p>
          <AddValue reportId={reportId} pageIndex={page.page_index} />
        </>
      ) : (
        <>
          <div className="flex flex-col gap-2 rounded-2xl bg-accent-soft/40 px-4 py-3" data-testid="review-summary">
            <p className="text-sm font-semibold">{t.review.progress(checked, total)}</p>
            <div
              className="h-2 overflow-hidden rounded-full bg-border"
              role="progressbar"
              aria-label={t.review.progress(checked, total)}
              aria-valuemin={0}
              aria-valuemax={total}
              aria-valuenow={checked}
            >
              <div className="h-full bg-accent transition-[width] duration-300" style={{ width: `${(checked / total) * 100}%` }} />
            </div>
            <p className="text-xs text-muted">{remaining === 0 ? t.review.allChecked : t.review.lead}</p>
            {remaining > 0 && (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={confirmRest}
                  disabled={confirmAll.isPending}
                  className="min-h-11 px-4 text-sm"
                  data-testid="confirm-all"
                >
                  {t.review.confirmAll(remaining)}
                </Button>
                <span className="text-xs text-muted">{t.review.confirmAllHint}</span>
              </div>
            )}
            {confirmed != null && confirmed.confirmed > 0 && remaining === 0 && (
              <p role="status" className="text-xs font-medium text-accent-strong">
                {t.review.confirmAllDone(confirmed.confirmed)}
              </p>
            )}
            {confirmed != null && confirmed.needs_look > 0 && remaining > 0 && (
              <p role="status" className="text-sm font-medium text-bad" data-testid="needs-look">
                {t.review.confirmAllNeedsLook(confirmed.needs_look)}
              </p>
            )}
            {confirmAll.error != null && <ErrorNote error={confirmAll.error} />}
          </div>
          <ul ref={list} className="flex flex-col gap-2">
            {page.items.map((it) => (
              <ItemRow
                key={it.id}
                reportId={reportId}
                page={pageInfo}
                item={it}
                active={it.item_index === activeIndex}
                onActivate={onActivate}
              />
            ))}
          </ul>
          <AddValue reportId={reportId} pageIndex={page.page_index} />
        </>
      )}
      <p className="text-xs text-muted">{t.detail.disclaimer}</p>
    </section>
  );
}
