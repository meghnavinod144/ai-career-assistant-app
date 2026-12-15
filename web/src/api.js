import { native, server, token } from "./native.js";

// Every request to our server goes through here.
export async function api(path, { body, form, method, raw } = {}) {
  const sending = body !== undefined || form !== undefined;
  let res;
  try {
    res = await fetch(`${server}/api/${path}`, {
      method: method || (sending ? "POST" : "GET"),
      headers: { "X-Career-App": "1", ...(native && { "X-Career-Phone": "1" }), ...(native && token.get() && { Authorization: `Bearer ${token.get()}` }), ...(body !== undefined && { "Content-Type": "application/json" }) },
      body: form || (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new Error("I can't reach the app. Check your connection and try again.");
  }
  if (!res.ok) {
    const { detail } = await res.json().catch(() => ({}));
    const error = new Error(typeof detail === "string" ? detail : "Check what you entered and try again.");
    error.status = res.status;
    throw error;
  }
  if (raw) return res.blob();
  const answer = await res.json();
  if (native && answer?.token) token.set(answer.token);
  if (native && (path === "signout" || path === "account/delete")) token.clear();
  return answer;
}
