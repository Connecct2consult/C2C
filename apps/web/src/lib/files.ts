import type { ApiSchemas } from "./types";

/** Company files (Phase 7, backlog E7-1 and E7-2). */
export type CompanyFile = ApiSchemas["FileOut"];
export type CompanyFileDetail = ApiSchemas["FileDetail"];
export type FilePage = ApiSchemas["FilePage"];

export const FILES_PAGE_SIZE = 50;
/** The same limit as the API (modules/files/checks.py), checked here first to save a long wait. */
export const MAX_FILE_BYTES = 8 * 1024 * 1024;
/** What the file picker offers; the API checks the contents. */
export const FILE_ACCEPT = ".pdf,.docx,.xlsx,.csv,.txt";

/** API error codes with their own explanation (messages: files.errors.<code>). */
export const FILE_ERRORS = [
  "file_type",
  "file_empty",
  "file_contents",
  "file_macros",
  "file_too_large",
  "file_name",
  "folder_name",
  "file_infected",
  "file_exists",
  "files_full",
  "uploads_closed",
  "scanner_unavailable",
  "storage_unavailable",
  "rate_limited",
] as const;
export type FileError = (typeof FILE_ERRORS)[number] | "unknown";

export function fileError(code: unknown): FileError {
  return FILE_ERRORS.find((c) => c === code) ?? "unknown";
}

/** "820 B", "12 KB", "3.4 MB" */
export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(/\.0$/, "")} MB`;
}
