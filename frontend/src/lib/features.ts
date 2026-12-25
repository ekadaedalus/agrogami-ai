/**
 * Every page in the app. The menu, page titles and tests all read this list. Text lives in messages/<language>/shared.json.
 *
 * `state` is the one flag per page: "open" needs no code, "code" needs the access code, "notBuilt" is still empty.
 * Change it when the page changes. A test compares it with the page itself.
 */
export type PageState = "open" | "code" | "notBuilt";

const page = <Href extends string>(href: Href, state: PageState) => ({ href, state });

export const FEATURE_GROUPS = [
  { id: "start", features: { home: page("/", "open"), demo: page("/demo", "open") } },
  {
    id: "borrower",
    features: {
      borrower: page("/borrower", "code"),
      addEvidence: page("/add-evidence", "code"),
      share: page("/share", "code"),
      passport: page("/passport", "code"),
    },
  },
  {
    id: "officer",
    features: {
      lender: page("/lender", "code"),
      console: page("/console", "code"),
      sources: page("/sources", "code"),
      nextSteps: page("/next-steps", "code"),
      affordability: page("/affordability", "code"),
      gaming: page("/gaming", "code"),
      seasonal: page("/seasonal", "code"),
      remittances: page("/remittances", "code"),
      monitoring: page("/monitoring", "code"),
      chat: page("/chat", "code"),
    },
  },
  {
    id: "trust",
    features: {
      modelCard: page("/model-card", "open"),
      safeguards: page("/safeguards", "open"),
      realRecords: page("/real-records", "code"),
      status: page("/status", "open"),
      system: page("/system", "code"),
    },
  },
  {
    id: "lenders",
    features: {
      pitch: page("/pitch", "open"),
      signup: page("/signup", "open"),
      secondCountry: page("/second-country", "open"),
    },
  },
  {
    id: "legal",
    features: {
      terms: page("/terms", "open"),
      privacy: page("/privacy", "open"),
      security: page("/security", "open"),
      accessibility: page("/accessibility", "open"),
    },
  },
] as const;

type UnionKeys<T> = T extends unknown ? keyof T : never;
export type FeatureId = UnionKeys<(typeof FEATURE_GROUPS)[number]["features"]>;
export type Feature = { id: FeatureId; href: string; state: PageState };

export const FEATURES: Feature[] = FEATURE_GROUPS.flatMap((group) =>
  Object.entries(group.features).map(([id, { href, state }]) => ({ id: id as FeatureId, href, state })),
);

export const isBuilt = (id: FeatureId) => FEATURES.some((feature) => feature.id === id && feature.state !== "notBuilt");
