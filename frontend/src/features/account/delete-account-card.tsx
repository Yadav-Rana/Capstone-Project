"use client";

import { useState } from "react";
import { Check, MailCheck, UserX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useLocale, useT } from "@/i18n/client";
import { useDeletionRequest, useRequestDeletion, useWithdrawDeletion } from "@/lib/api/account";
import type { DeletionReason, DeletionRequest } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "@/features/reports/error-note";

const REASONS: DeletionReason[] = ["privacy", "not_useful", "hard_to_use", "other_app", "other"];
const NOTE_MAX = 1000;

/** The last card on Profile: ask us to erase the whole account. The app
 * never erases on its own - the request goes to the owner, who does it by
 * hand and replies - so this only records the ask and lets the user take
 * it back. Reached from the consent notice as /profile#delete-account. */
export function DeleteAccountCard() {
  const request = useDeletionRequest();
  // a withdrawal says so once, on the card it returns to
  const [withdrawn, setWithdrawn] = useState(false);
  if (request.isPending) return null;
  return (
    <Card
      id="delete-account"
      className="scroll-mt-24 p-5 flex flex-col gap-4 border-bad/25"
      data-testid="delete-account-card"
    >
      {request.error ? <ErrorNote error={request.error} /> : request.data ? (
        <Requested req={request.data} onWithdrawn={() => setWithdrawn(true)} />
      ) : (
        <Ask withdrawn={withdrawn} />
      )}
    </Card>
  );
}

function Header({ title, body, done = false }: { title: string; body: string; done?: boolean }) {
  const Icon = done ? MailCheck : UserX;
  return (
    <div className="flex items-start gap-3">
      <span aria-hidden className="size-10 shrink-0 rounded-2xl grid place-items-center bg-bad-soft text-bad">
        <Icon className="size-5" />
      </span>
      <div className="min-w-0">
        <h2 className="text-lg font-bold leading-snug">{title}</h2>
        <p className="text-sm text-fg/85 mt-1">{body}</p>
      </div>
    </div>
  );
}

function Ask({ withdrawn }: { withdrawn: boolean }) {
  const t = useT().account;
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <>
        <Header title={t.title} body={t.lead} />
        {withdrawn && (
          <p className="text-sm font-medium text-accent-strong" role="status">
            {t.withdrawn}
          </p>
        )}
        <Button
          type="button"
          variant="danger"
          onClick={() => setOpen(true)}
          data-testid="delete-account-open"
        >
          {t.open}
        </Button>
      </>
    );
  }
  return <AskForm onCancel={() => setOpen(false)} />;
}

function AskForm({ onCancel }: { onCancel: () => void }) {
  const t = useT().account;
  const send = useRequestDeletion();
  const [reason, setReason] = useState<DeletionReason | null>(null);
  const [note, setNote] = useState("");
  const reveal = useReveal<HTMLFormElement>();

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!reason) return;
    send.mutate({ reason, note: note.trim() || null });
  }

  return (
    <form ref={reveal} onSubmit={submit} className="flex flex-col gap-4" data-testid="delete-account-form">
      <Header title={t.title} body={t.lead} />
      <fieldset className="flex flex-col gap-2">
        <legend className="font-semibold">{t.formTitle}</legend>
        <p className="text-xs text-muted mb-1">{t.formLead}</p>
        <div className="flex flex-col gap-2" role="radiogroup">
          {REASONS.map((r) => {
            const on = reason === r;
            return (
              <label
                key={r}
                className={cn(
                  "min-h-12 flex items-center gap-3 rounded-2xl border px-4 cursor-pointer transition-colors",
                  on ? "border-bad/60 bg-bad-soft/60" : "border-border bg-surface hover:bg-surface-2",
                )}
              >
                <input
                  type="radio"
                  name="reason"
                  value={r}
                  checked={on}
                  onChange={() => setReason(r)}
                  className="sr-only"
                />
                <span
                  aria-hidden
                  className={cn(
                    "size-5 shrink-0 rounded-full border-2 grid place-items-center",
                    on ? "border-bad bg-bad text-white" : "border-border",
                  )}
                >
                  {on && <Check className="size-3" strokeWidth={3} />}
                </span>
                <span className="text-sm font-medium">{t.reasons[r]}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
      <label className="flex flex-col gap-1.5">
        <span className="font-semibold text-sm">{t.noteLabel}</span>
        <textarea
          rows={3}
          maxLength={NOTE_MAX}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          className="w-full rounded-2xl border border-border bg-surface px-4 py-3 text-base focus:border-accent resize-y"
          data-testid="delete-account-note"
        />
        <span className="text-xs text-muted self-end tabular-nums">
          {note.length}/{NOTE_MAX}
        </span>
      </label>
      <p className="text-sm text-fg/85 rounded-2xl bg-surface-2 px-4 py-3">{t.whatHappens}</p>
      {send.error && <ErrorNote error={send.error} />}
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          disabled={!reason || send.isPending}
          className="bg-bad text-white hover:bg-bad/90"
          data-testid="delete-account-send"
        >
          {send.isPending ? t.sending : t.send}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel} disabled={send.isPending}>
          {t.cancel}
        </Button>
      </div>
    </form>
  );
}

function Requested({ req, onWithdrawn }: { req: DeletionRequest; onWithdrawn: () => void }) {
  const t = useT().account;
  const locale = useLocale();
  const withdraw = useWithdrawDeletion();
  return (
    <div className="flex flex-col gap-4" data-testid="delete-account-requested">
      <Header title={t.sentTitle} body={t.sentBody(formatDate(req.created_at, locale))} done />
      <dl className="text-sm rounded-2xl bg-surface-2 px-4 py-3 flex flex-col gap-1">
        <div className="flex flex-wrap gap-x-2">
          <dt className="text-muted">{t.formTitle}</dt>
          <dd className="font-medium">{t.reasons[req.reason]}</dd>
        </div>
        {req.note && <dd className="text-fg/85 whitespace-pre-line break-words">“{req.note}”</dd>}
        {req.email && <dd className="text-fg/85">{t.replyTo(req.email)}</dd>}
      </dl>
      {withdraw.error && <ErrorNote error={withdraw.error} />}
      <Button
        type="button"
        variant="secondary"
        onClick={() => withdraw.mutateAsync().then(onWithdrawn, () => undefined)}
        disabled={withdraw.isPending}
        data-testid="delete-account-withdraw"
      >
        {withdraw.isPending ? t.withdrawing : t.withdraw}
      </Button>
    </div>
  );
}
