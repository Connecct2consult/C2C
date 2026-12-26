import { describe, expect, it } from "vitest";
import en from "../../../messages/en.json";
import { FILE_ERRORS, type FilePage, attachable, excerpt, fileError, formatSize } from "../files";
import { orgNav, uiPermissions, visibleNav } from "../navigation";

describe("company files", () => {
  it("offers only files with readable text to attach", () => {
    const file = (id: string, text_status: "ready" | "empty" | "failed") =>
      ({ id, name: `${id}.txt`, folder: "", kind: "txt", text_status }) as FilePage["items"][number];
    const page = { items: [file("a", "ready"), file("b", "empty"), file("c", "failed")], total: 3 } as FilePage;
    expect(attachable(page)).toEqual([{ id: "a", name: "a.txt", folder: "", kind: "txt" }]);
  });

  it("shows sizes people can read", () => {
    expect([0, 1023, 1024, 1536, 1048576, 3565158, 8388608].map(formatSize)).toEqual(["0 B", "1023 B", "1 KB", "2 KB", "1 MB", "3.4 MB", "8 MB"]);
  });
  it("explains every refusal in plain words", () => {
    for (const code of [...FILE_ERRORS, "unknown"]) expect(en.files.errors).toHaveProperty(code);
    expect(fileError("file_type")).toBe("file_type");
    expect(fileError("something new")).toBe("unknown");
    expect(fileError(undefined)).toBe("unknown");
  });
  it("is in the menu for every company role, and only some may manage", () => {
    const roles = ["org_owner", "org_admin", "finance_manager", "department_manager", "standard_employee", "read_only_viewer"];
    for (const r of roles) expect(visibleNav(orgNav("o1"), uiPermissions(r)).map((i) => i.label)).toContain("navFiles");
    expect(roles.filter((r) => uiPermissions(r).has("knowledge.manage"))).toEqual(["org_owner", "org_admin", "department_manager"]);
  });

  it("shortens found text at a word", () => {
    expect(excerpt("  Sick leave\n\nis 10 days.  ")).toBe("Sick leave is 10 days.");
    const long = "word ".repeat(100);
    const short = excerpt(long, 50);
    expect(short.length).toBeLessThanOrEqual(51);
    expect(short.endsWith("word…")).toBe(true);
  });
});
