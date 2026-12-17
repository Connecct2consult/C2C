import { describe, expect, it, vi } from "vitest";
import { staticEnquirySubmitter, web3formsBody } from "../site/enquiry-static";
import { WEB3FORMS_ENDPOINT } from "../site/static-site";

const t = (key: string) => `t:${key}`;

function form(values: Record<string, string>): FormData {
  const fd = new FormData();
  for (const [k, v] of Object.entries(values)) fd.set(k, v);
  return fd;
}

const valid = {
  kind: "contact",
  name: "Test Visitor",
  email: "visitor@example.com",
  topic: "advisory",
  message: "A synthetic message, long enough.",
  consent: "on",
};

const ok = () => new Response(JSON.stringify({ success: true }), { status: 200 });

describe("static (GitHub Pages) enquiry form", () => {
  it("sends a valid enquiry to Web3Forms and reports it sent", async () => {
    const send = vi.fn(async () => ok());
    const result = await staticEnquirySubmitter(t, "key-123", send as unknown as typeof fetch)(undefined, form(valid));
    expect(result).toEqual({ status: "sent", email: "visitor@example.com" });
    expect(send).toHaveBeenCalledTimes(1);
    const [url, init] = send.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe(WEB3FORMS_ENDPOINT);
    const body = JSON.parse(String(init.body));
    expect(body).toMatchObject({ access_key: "key-123", name: "Test Visitor", email: "visitor@example.com", topic: "t:topics.advisory" });
  });

  it("shows field errors and sends nothing when the form is invalid", async () => {
    const send = vi.fn(async () => ok());
    const result = await staticEnquirySubmitter(t, "key-123", send as unknown as typeof fetch)(undefined, form({ ...valid, email: "nope" }));
    expect(result?.status).toBe("error");
    expect(result?.fieldErrors?.email).toBe("t:validation.email");
    expect(send).not.toHaveBeenCalled();
  });

  it("pretends success for the spam trap without sending", async () => {
    const send = vi.fn(async () => ok());
    const result = await staticEnquirySubmitter(t, "key-123", send as unknown as typeof fetch)(undefined, form({ ...valid, website: "spam" }));
    expect(result?.status).toBe("sent");
    expect(send).not.toHaveBeenCalled();
  });

  it("says the form is not connected when no key was set", async () => {
    const send = vi.fn(async () => ok());
    const result = await staticEnquirySubmitter(t, undefined, send as unknown as typeof fetch)(undefined, form(valid));
    expect(result).toMatchObject({ status: "error", error: "t:notConnected" });
    expect(send).not.toHaveBeenCalled();
  });

  it("keeps what was typed and asks to retry when Web3Forms refuses", async () => {
    const send = vi.fn(async () => new Response(JSON.stringify({ success: false }), { status: 400 }));
    const result = await staticEnquirySubmitter(t, "key-123", send as unknown as typeof fetch)(undefined, form(valid));
    expect(result).toMatchObject({ status: "error", error: "t:errorGeneric", values: { name: "Test Visitor" } });
  });

  it("labels a booking request in the email subject", () => {
    const body = web3formsBody(
      { kind: "consultation", name: "A B", email: "a@example.com", topic: "ai", consent: "on", preferredTimes: "Mon am" },
      "k",
      "AI",
    );
    expect(body.subject).toBe("Consultation request: AI (A B)");
    expect(body["preferred times"]).toBe("Mon am");
    expect(body.message).toBeUndefined();
  });
});
