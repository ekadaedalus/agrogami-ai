import type borrower from "../../messages/en/borrower.json";
import type channels from "../../messages/en/channels.json";
import type chat from "../../messages/en/chat.json";
import type demo from "../../messages/en/demo.json";
import type evidence from "../../messages/en/evidence.json";
import type lending from "../../messages/en/lending.json";
import type operations from "../../messages/en/operations.json";
import type shared from "../../messages/en/shared.json";
import type trust from "../../messages/en/trust.json";
import type { Locale } from "./config";

// Makes a misspelled message key a type error.
declare module "next-intl" {
  interface AppConfig {
    Locale: Locale;
    Messages: {
      shared: typeof shared;
      evidence: typeof evidence;
      lending: typeof lending;
      operations: typeof operations;
      trust: typeof trust;
      chat: typeof chat;
      borrower: typeof borrower;
      demo: typeof demo;
      channels: typeof channels;
    };
  }
}
