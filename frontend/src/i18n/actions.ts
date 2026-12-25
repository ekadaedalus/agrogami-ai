"use server";

import { cookies } from "next/headers";
import { LOCALE_COOKIE, toLocale } from "./config";

export async function setLanguage(form: FormData) {
  (await cookies()).set(LOCALE_COOKIE, toLocale(form.get("language")?.toString()), {
    maxAge: 60 * 60 * 24 * 365,
    sameSite: "lax",
  });
}
