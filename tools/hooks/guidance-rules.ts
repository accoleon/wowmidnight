/**
 * Guidance files state the current rule, nothing else. Who asked for a rule,
 * when, and which item, patch or run led to it belongs in the commit message, never
 * in a file a session loads: a dated quote reads as authority and an incident story as a pattern to match.
 *
 * Shared by the PreToolUse hook (refuses an edit that adds a marker to any guidance file) and
 * tools/tests/guidance-prose.ts (the check.sh lint: no marker at all in the linted files).
 */

/**
 * Every file a session loads as guidance: any tracked markdown outside the vendored trees, the agent
 * files, and the traps registry. `docs/evidence/` (a set's directory name is its item id) is exempt, at the
 * repo root and inside a slice's release tree (`stacks/active/<slice>/tree/docs/evidence/`).
 */
export const GUIDANCE_PATH =
  /^(?!(?:trinitycore|third-party-cores|client|(?:stacks\/active\/[^/]+\/tree\/)?docs\/evidence)\/)(?:.+\.md|tools\/traps\/registry\.jsonl)$/;

/** The guidance files the lint holds to zero markers: all of them. */
export const LINTED_PATH = GUIDANCE_PATH;

/** Markers checked on the text with backticked code spans removed (a quoted date or `run 1` is code, not history). */
const PROSE_ONLY_MARKERS: RegExp[] = [
  /\b[Rr]uns? \d+(?:-\d+)?\b/g, //                              run 1, runs 2-7
  /\b20\d{2}-\d{2}-\d{2}\b/g, //                                any ISO date
  /\(user preference\)/g, //                                    a person cited as the authority
  /\b[Tt]he user (?:said|wanted|wants|prefers|preferred|insisted|complained)\b/g,
  /\buser's (?:preference|wish|words)\b/g,
  /\bas before\b/g, //                                          changelog wording
  /\b[Pp]reviously\b/g,
  /\bthe old (?:rule|way|behaviou?r)\b/g,
  /\bcost a run\b/g, //                                         an incident told as the reason
  /\*\*Status:\*\*/g, //                                        a progress note
  /^#+ .*\((?:done|shipped)\)/gm,
  /\bnot (?:implemented yet|yet implemented)\b/g,
  /\buntried\b/g, //                                            a next step left in guidance
];

const MARKERS: RegExp[] = [
  /\b[Uu]ser(?: decision| steering)?,? \d{4}-\d{2}-\d{2}/g, // (user 2026-10-19: "...")
  /\(user\b[,:]/g, //                                           (user: "...")
  /\b[Ii]tems? #?\d{2,4}\b/g, //                                item 571, items 687/735
  /\b[Ii]tem-\d+/g, //                                          item-571
  /\b[Ss]lices? \d{3}\b/g, //                                   slice 571
  /(?<![\w&/#-])#\d{2,4}\b/g, //                                 #571
  /\b[Pp]atch(?:es)? 0\d{3}\b/g, //                             patch 0078
  /\b[Pp]atch \d{4}\b/g, //                                     patch 2026
  /^\|\s*\d{3}\s*\|/gm, //                                       | 571 | table cell that is an item id
  /docs\/history\//g, //                                        the deleted history directory
];

/** Every history marker in `text`, in order of the patterns above. */
export function markers(text: string): string[] {
  const out: string[] = [];
  for (const re of MARKERS) for (const m of text.matchAll(re)) out.push(m[0]);
  const prose = text.replace(/`[^`\n]*`/g, "``");
  for (const re of PROSE_ONLY_MARKERS) for (const m of prose.matchAll(re)) out.push(m[0]);
  return out;
}

/** The markers `after` has beyond those already in `before` (a multiset difference). */
export function addedMarkers(before: string, after: string): string[] {
  const have = new Map<string, number>();
  for (const m of markers(before)) have.set(m, (have.get(m) ?? 0) + 1);
  const added: string[] = [];
  for (const m of markers(after)) {
    const n = have.get(m) ?? 0;
    if (n > 0) have.set(m, n - 1);
    else added.push(m);
  }
  return added;
}

export function guidanceRefusal(rel: string, added: string[]): string {
  const shown = [...new Set(added)].slice(0, 5).map((m) => `"${m}"`).join(", ");
  return (
    `guidance-guard: ${rel} states the current rule only; this edit adds ${shown}. Write the rule itself, ` +
    `present tense, without the date, item/patch/run number, user quote or incident story - that history ` +
    `goes in the commit message.`
  );
}

import { COMMENT_RULE, codeCommentMarkers, commentLang } from "../../framework/lib/code-comment-markers.mjs";

/** History markers in code comments (C++ and SQL): the definition lives in the framework guard module. */
export { COMMENT_RULE, codeCommentMarkers, commentLang };

/** The comment markers `after` has beyond those already in `before` (a multiset difference). */
export function addedCommentMarkers(before: string, after: string, lang: "cpp" | "sql"): string[] {
  const have = new Map<string, number>();
  for (const m of codeCommentMarkers(before, lang)) have.set(m, (have.get(m) ?? 0) + 1);
  const added: string[] = [];
  for (const m of codeCommentMarkers(after, lang)) {
    const n = have.get(m) ?? 0;
    if (n > 0) have.set(m, n - 1);
    else added.push(m);
  }
  return added;
}

export function commentRefusal(rel: string, added: string[]): string {
  const shown = [...new Set(added)].slice(0, 5).map((m) => `"${m}"`).join(", ");
  return `comment-guard: ${rel} adds a history marker (${shown}) to a comment; ${COMMENT_RULE}.`;
}
