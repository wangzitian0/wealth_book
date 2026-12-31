import type en from "./messages/en";
import type { Locale } from "./locale";

// A key that is not there fails the type check, in `useTranslations` and its like.
declare module "next-intl" {
  interface AppConfig {
    Locale: Locale;
    Messages: typeof en;
  }
}
