import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import { LOCALE_COOKIE, localeOf } from "./locale";
import { MESSAGES } from "./messages";

export default getRequestConfig(async () => {
  const chosen = (await cookies()).get(LOCALE_COOKIE)?.value;
  const locale = localeOf(chosen, (await headers()).get("accept-language"));
  // Days of the books are read and written as days: no time zone moves them.
  return { locale, messages: MESSAGES[locale], timeZone: "UTC" };
});
