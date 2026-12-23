"use strict";
const login = document.querySelector("#login"), dashboard = document.querySelector("#dashboard"),
  note = document.querySelector("#message"), signout = document.querySelector("#signout"),
  change = document.querySelector("#password-change");
let token, person;
const el = (tag, value = "") => Object.assign(document.createElement(tag), {textContent: value});
function field(form, label, input, name) {
  const node = el("label", label); input.name = name;
  node.append(input); form.append(node); return input;
}
function clear() {
  token = person = null; login.hidden = false; signout.hidden = true;
  change.hidden = true; change.reset(); dashboard.replaceChildren();
}
async function api(path, method = "GET", data) {
  const headers = {"Content-Type": "application/json"};
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch("/api" + path, {method, headers, body: data === undefined ? undefined : JSON.stringify(data), cache: "no-store"});
  if (response.status === 401) clear();
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw Error(response.status === 401 ? "Sign-in failed or expired." : typeof detail === "string"
      ? detail : "Request could not be completed (" + response.status + ").");
  }
  return response.json();
}
async function load() {
  const data = await api("/marketing/workspace");
  dashboard.replaceChildren(el("h2", person + " · " + data.role));
  for (const [title, rows, render] of [
    [data.read_only ? "Atmakosh tasks" : "My tasks", data.tasks, row => task(row, data.read_only)],
    [data.read_only ? "Atmakosh campaigns" : "My campaigns", data.campaigns, row => campaign(row, data.read_only)],
    [data.read_only ? "Atmakosh partners" : "My partner follow-ups", data.partners, partner],
  ]) {
    dashboard.append(el("h3", title));
    if (!rows.length) dashboard.append(el("p", "Nothing assigned yet."));
    for (const row of rows) dashboard.append(render(row));
  }
}
function bind(form, save, message) {
  const submit = el("button", message);
  form.append(submit);
  form.onsubmit = async event => {
    event.preventDefault(); submit.disabled = true; note.textContent = "";
    try { await save(Object.fromEntries(new FormData(form))); await load(); note.textContent = "Saved."; }
    catch (err) { note.textContent = err.message; }
    finally { submit.disabled = false; }
  };
}
function task(row, readOnly) {
  if (readOnly) {
    const article = el("article");
    article.append(el("h4",row.task_id+" · "+row.description),el("p",row.status));
    return article;
  }
  const form = el("form"); form.append(el("h4", row.task_id + " · " + row.description));
  if (row.due_date || row.kpi) form.append(el("p", [row.due_date, row.kpi].filter(Boolean).join(" · ")));
  const select = field(form, "Status", el("select"), "status");
  for (const status of ["Not started", "In progress", "Blocked", "Done"]) select.add(new Option(status, status));
  select.value = row.status;
  Object.assign(field(form, "Notes", el("textarea"), "notes"), {value: row.notes || "", maxLength: 2000});
  bind(form, data => api("/marketing/tasks/" + row.id, "PATCH", data), "Save task");
  return form;
}
function campaign(row, readOnly) {
  const form = el(readOnly ? "article" : "form"); form.append(el("h4", row.name + " · " + row.status),
    el("p", row.result_count ? row.signups + " sign-ups · " + row.conversions + " conversions · US$" + row.spend_usd + " reported spend" : "No results logged."));
  if (readOnly) return form;
  Object.assign(field(form, "Result date", el("input"), "date"), {type: "date", required: true});
  const metrics = {sent: "Sent", replies: "Replies", meetings: "Meetings", signups: "Sign-ups", conversions: "Conversions", spend_usd: "Spend (USD)"};
  for (const [key, title] of Object.entries(metrics))
    Object.assign(field(form, title, el("input"), key), {type: "number", min: 0, step: key === "spend_usd" ? "0.01" : "1", value: "0", required: true});
  field(form, "Evidence notes", el("textarea"), "notes").maxLength = 2000;
  bind(form, data => {
    for (const key of Object.keys(metrics)) data[key] = Number(data[key]);
    return api("/marketing/campaigns/" + row.id + "/results", "POST", data);
  }, "Log campaign result");
  return form;
}
function partner(row) {
  const article = el("article");
  article.append(el("h4", row.name + " · " + row.stage), el("p", [row.next_step, row.next_step_date].filter(Boolean).join(" · ") || "No next step recorded."));
  return article;
}
login.onsubmit = async event => {
  event.preventDefault(); note.textContent = "";
  const button = login.querySelector("button"); button.disabled = true;
  try {
    const result = await api("/auth/login", "POST", Object.fromEntries(new FormData(login)));
    if (result.user.work_scope !== "weddingos_marketing") throw Error("A WeddingOS marketing seat is required.");
    token = result.token; person = result.user.name;
    if (result.user.change_required) {
      login.hidden = true; signout.hidden = false; change.hidden = false;
      change.elements.current.focus();
    } else { await load(); login.hidden = true; signout.hidden = false; }
  } catch (err) { clear(); note.textContent = err.message; }
  finally { button.disabled = false; login.reset(); }
};
change.onsubmit = async event => {
  event.preventDefault(); note.textContent = "";
  const button = change.querySelector("button"); button.disabled = true;
  try {
    await api("/marketing/password", "POST", Object.fromEntries(new FormData(change)));
    clear(); note.textContent = "Password changed. Sign in with your new password.";
    login.elements.email.focus();
  } catch (err) { note.textContent = err.message; }
  finally { button.disabled = false; change.reset(); }
};
signout.onclick = () => { clear(); note.textContent = "Signed out."; };
