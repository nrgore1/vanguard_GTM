import { useState } from "react";
import { api, type TaskStatus } from "../lib/api";
import { useAuth, useLoad } from "../lib/auth";
import { ErrorNote, Spinner } from "../components/ui";

export default function MarketingWorkspace() {
  const { user, logout } = useAuth();
  const { data, error, loading, reload } = useLoad(api.marketingWorkspace);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const save = async (operation: () => Promise<unknown>, success: string) => {
    setSaving(true); setFailure(null); setMessage("");
    try { await operation(); setMessage(success); reload(); }
    catch (err) { setFailure(err); }
    finally { setSaving(false); }
  };
  return <main className="mx-auto max-w-4xl space-y-6 p-6">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div><p className="text-muted">WeddingOS · Partner / marketing lead</p>
        <h1 className="font-serif text-3xl">{user?.name}’s marketing dashboard</h1></div>
      <button type="button" onClick={logout}>Sign out</button>
    </header>
    <p>Track your assigned work, review partner next steps, and log observed results for your campaigns. Logging results does not send outreach.</p>
    <div role="status">{message}</div>
    <ErrorNote error={error ?? failure} />
    {loading && !data && <Spinner />}
    {data && <>
      <section aria-labelledby="my-marketing-tasks"><h2 id="my-marketing-tasks" className="text-xl">My tasks</h2>
        {!data.tasks.length && <p>No tasks assigned yet.</p>}
        {data.tasks.map(t => <form key={t.id + ":" + t.status + ":" + t.notes} className="my-2 grid gap-2 rounded border border-line p-3" onSubmit={e => {
          e.preventDefault(); const f = new FormData(e.currentTarget);
          void save(() => api.marketingTask(t.id, f.get("status") as TaskStatus, String(f.get("notes"))), "Task updated.");
        }}>
          <h3>{t.task_id} · {t.description}</h3><p>{t.kpi} {t.due_date && "· Due " + t.due_date}</p>
          <label>Status <select name="status" defaultValue={t.status}>{["Not started", "In progress", "Blocked", "Done"].map(s => <option key={s}>{s}</option>)}</select></label>
          <label>Notes <textarea name="notes" defaultValue={t.notes ?? ""} maxLength={2000} /></label>
          <button disabled={saving}>Save task</button>
        </form>)}
      </section>
      <section aria-labelledby="my-marketing-campaigns"><h2 id="my-marketing-campaigns" className="text-xl">My campaigns</h2>
        {!data.campaigns.length && <p>No campaigns assigned yet.</p>}
        {data.campaigns.map(c => <details key={c.id} className="my-2 rounded border border-line p-3">
          <summary>{c.name} · {c.status}</summary>
          <p>{c.signups} sign-ups · {c.conversions} conversions · US${c.spend_usd} reported spend</p>
          <form className="my-2 grid gap-2" onSubmit={e => {
            e.preventDefault(); const form = e.currentTarget; const f = new FormData(form);
            const result = { date: String(f.get("date")), sent: Number(f.get("sent")), replies: Number(f.get("replies")),
              meetings: Number(f.get("meetings")), signups: Number(f.get("signups")), conversions: Number(f.get("conversions")),
              spend_usd: Number(f.get("spend")), notes: String(f.get("notes")) };
            void save(async () => { await api.marketingResult(c.id, result); form.reset(); }, "Campaign result logged.");
          }}>
            <label>Result date <input name="date" type="date" required /></label>
            {[["sent", "Sent"], ["replies", "Replies"], ["meetings", "Meetings"], ["signups", "Sign-ups"], ["conversions", "Conversions"], ["spend", "Spend (USD)"]].map(([key, label]) =>
              <label key={key}>{label} <input name={key} type="number" min="0" step={key === "spend" ? "0.01" : "1"} defaultValue={0} required /></label>)}
            <label>Evidence notes <textarea name="notes" maxLength={2000} /></label>
            <button disabled={saving}>Log campaign result</button>
          </form>
        </details>)}
      </section>
      <section aria-labelledby="my-marketing-partners"><h2 id="my-marketing-partners" className="text-xl">My partner follow-ups</h2>
        {!data.partners.length && <p>No partners assigned yet.</p>}
        <ul>{data.partners.map(p => <li key={p.id}>{p.name} · {p.stage} · {p.next_step || "No next step recorded"} {p.next_step_date}</li>)}</ul>
      </section>
    </>}
  </main>;
}
