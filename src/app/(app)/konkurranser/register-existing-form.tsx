"use client";

import { useActionState, useState } from "react";
import { useRouter } from "next/navigation";
import { registerExistingContest } from "./actions";
import { Button, Card, Field, Input, Notice, Select } from "@/components/ui";

export interface CandidatePost {
  id: string;
  label: string;
  facebookUrl: string | null;
}

export function RegisterExistingForm({ candidates, defaultEnd }: { candidates: CandidatePost[]; defaultEnd: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(candidates.length > 0);
  const [postId, setPostId] = useState(candidates[0]?.id ?? "");
  const [state, action, pending] = useActionState(async (prev: Awaited<ReturnType<typeof registerExistingContest>> | undefined, fd: FormData) => {
    const r = await registerExistingContest(prev, fd);
    if (r.ok && r.data) router.push(`/konkurranser/${r.data.id}`);
    return r;
  }, undefined);

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg">Har du allerede en konkurranse gående?</h2>
        {!open && (
          <Button variant="secondary" onClick={() => setOpen(true)}>
            Registrer eksisterende konkurranse
          </Button>
        )}
      </div>
      <p className="mt-1 text-sm text-ink-soft">
        For konkurranser som er kunngjort som et vanlig innlegg eller direkte på Facebook. Da kan du trekke vinneren her og få et vinnerinnlegg til godkjenning. Det lages ingen ny kunngjøring.
      </p>
      {open && (
        <form action={action} className="mt-4 flex flex-col gap-4">
          {state && !state.ok && <Notice tone="error">{state.error}</Notice>}
          {candidates.length > 0 && (
            <Field label="Konkurranseinnlegget i appen" htmlFor="existing_post_id" hint="Innlegg i appen som ser ut som konkurranser. Velg «Ingen» hvis det ble lagt ut direkte på Facebook.">
              <Select id="existing_post_id" name="existing_post_id" value={postId} onChange={(e) => setPostId(e.target.value)}>
                <option value="">Ingen – lagt ut direkte på Facebook</option>
                {candidates.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          {(!postId || !candidates.find((c) => c.id === postId)?.facebookUrl) && (
            <Field label="Lenke til innlegget på Facebook (valgfritt)" htmlFor="facebook_url">
              <Input id="facebook_url" name="facebook_url" type="url" placeholder="https://www.facebook.com/…" />
            </Field>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Tittel" htmlFor="ex_title">
              <Input id="ex_title" name="title" required maxLength={200} placeholder="F.eks. Vinn en familieflis" />
            </Field>
            <Field label="Premie" htmlFor="ex_prize">
              <Input id="ex_prize" name="prize" required maxLength={500} />
            </Field>
          </div>
          <Field label="Spørsmål deltakerne svarte på (valgfritt)" htmlFor="ex_question">
            <Input id="ex_question" name="question" maxLength={300} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Frist (norsk tid)" htmlFor="ex_ends">
              <Input id="ex_ends" name="ends_at" type="datetime-local" required defaultValue={defaultEnd} />
            </Field>
            <Field label="Vinner kunngjøres" htmlFor="ex_announce" hint="Tomt = én time etter fristen">
              <Input id="ex_announce" name="announce_at" type="datetime-local" />
            </Field>
            <Field label="Antall vinnere" htmlFor="ex_winners">
              <Input id="ex_winners" name="winner_count" type="number" min={1} max={10} defaultValue={1} />
            </Field>
          </div>
          <details className="text-sm">
            <summary className="cursor-pointer text-ink-soft">Flere valg (start, deltakelse, alder, levering)</summary>
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <Field label="Start (valgfritt)" htmlFor="ex_starts">
                <Input id="ex_starts" name="starts_at" type="datetime-local" />
              </Field>
              <Field label="Slik deltok man" htmlFor="ex_entry">
                <Select id="ex_entry" name="entry_method" defaultValue="kommentar">
                  <option value="kommentar">Kommenterte innlegget</option>
                  <option value="kommentar_like">Likte og kommenterte innlegget</option>
                </Select>
              </Field>
              <Field label="Aldersgrense" htmlFor="ex_age">
                <Input id="ex_age" name="min_age" type="number" min={13} max={99} defaultValue={18} />
              </Field>
              <Field label="Bosatt i" htmlFor="ex_region">
                <Input id="ex_region" name="region" defaultValue="Norge" maxLength={100} />
              </Field>
              <Field label="Om levering av premien" htmlFor="ex_delivery">
                <Input id="ex_delivery" name="delivery_note" maxLength={300} defaultValue="Premien sendes gratis til vinneren." />
              </Field>
            </div>
          </details>
          <Button type="submit" disabled={pending} className="self-start">
            {pending ? "Registrerer …" : "Registrer konkurranse"}
          </Button>
        </form>
      )}
    </Card>
  );
}
