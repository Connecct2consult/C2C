import type { Instrumentation } from "next";
import { reportError } from "@/lib/error-report";

/** Server errors (pages, server actions, route handlers) go to Sentry when SENTRY_DSN is set. */
export const onRequestError: Instrumentation.onRequestError = async (err, request, context) => {
  await reportError(err, {
    method: request.method,
    path: request.path,
    routePath: context.routePath,
    routeType: context.routeType,
  });
};
