import { confirmedChoice, type Decision } from "@/lib/decision";

type Props = {
  checks: { id: string; label: string; body: string }[];
  labels: Record<Decision, string>;
  confirmed?: Record<string, unknown>;
};

/** These controls and their confirmation work even when browser scripts are blocked. */
export function CheckDecisions({ checks, labels, confirmed }: Props) {
  return checks.map(({ id, label, body }) =>
    confirmed ? (
      <div key={id} className="space-y-2 rounded-control border border-line p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <strong>{label}</strong>
          <span>{labels[confirmedChoice(id, confirmed)]}</span>
        </div>
        {confirmedChoice(id, confirmed) === "agree" ? (
          <p className="whitespace-pre-line text-sm leading-7">{body}</p>
        ) : null}
      </div>
    ) : (
      <fieldset key={id} className="space-y-2">
        <legend className="font-medium">{label}</legend>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {(["later", "agree", "decline"] as const).map((decision) => (
            <label
              key={decision}
              className="flex min-h-12 cursor-pointer items-center gap-2 rounded-control border border-line px-3 py-2 text-sm has-checked:border-current has-checked:bg-sunken"
            >
              <input
                type="radio"
                name={`decision.${id}`}
                value={decision}
                defaultChecked={decision === "later"}
                className="size-5 shrink-0 accent-[var(--color-product-strong)]"
              />
              {labels[decision]}
            </label>
          ))}
        </div>
      </fieldset>
    ),
  );
}
