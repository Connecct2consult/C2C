import { describe, expect, it } from "vitest";
import { parseCalBookingUrl } from "../site/booking";

describe("parseCalBookingUrl (booking calendar, E3-7)", () => {
  it("builds the page and origin from a Cal booking link", () => {
    expect(parseCalBookingUrl("http://localhost:3002/c2c/consultation")).toEqual({
      pageUrl: "http://localhost:3002/c2c/consultation",
      origin: "http://localhost:3002",
    });
  });
  it("accepts trailing slashes, an /embed link and query options", () => {
    expect(parseCalBookingUrl(" https://cal.example.com/c2c/consultation/ ")?.pageUrl).toBe("https://cal.example.com/c2c/consultation");
    expect(parseCalBookingUrl("https://cal.example.com/c2c/consultation/embed")?.pageUrl).toBe("https://cal.example.com/c2c/consultation");
    expect(parseCalBookingUrl("https://cal.example.com/c2c/consultation?theme=light")?.pageUrl).toBe(
      "https://cal.example.com/c2c/consultation?theme=light",
    );
  });
  it("turns the calendar off for empty, unsafe or incomplete values", () => {
    for (const bad of [undefined, "", "   ", "not a url", "javascript:alert(1)", "ftp://cal.example.com/c2c/x", "https://cal.example.com/", "https://u:p@cal.example.com/c2c/x"]) {
      expect(parseCalBookingUrl(bad)).toBeNull();
    }
  });
});
