"use client";

import { ApplicantPage } from "./applicant-page";
import { LoadedChecks } from "./checks";
import { LoadedFigures } from "./figures";
import { Loan } from "./loan";
import { LoadedSignals } from "./signals";

/** Each page opens on the synthetic applicant that shows its feature best. */
export const SourcesContent = () => <ApplicantPage prefer="rahim">{(id) => <LoadedFigures applicantId={id} />}</ApplicantPage>;
export const NextStepsContent = () => <ApplicantPage prefer="statement">{(id) => <LoadedChecks applicantId={id} />}</ApplicantPage>;
export const AffordabilityContent = () => <ApplicantPage prefer="rahim">{(id) => <Loan applicantId={id} />}</ApplicantPage>;
export const GamingContent = () => <ApplicantPage prefer="patterns">{(id) => <LoadedSignals applicantId={id} />}</ApplicantPage>;
