/**
 * History markers in code comments: a comment states what the code does or a reason the code cannot
 * show, in present tense. A roadmap item, run, patch or slice number, a date or an evidence count belongs
 * in the commit message and the roadmap record.
 *
 * Dependency-free so `guards.mjs` (the integration blocker), `tools/hooks/guidance-rules.ts` (the
 * PreToolUse refusal) and `tools/tests/code-comment-markers.ts` (the check.sh suite) share one definition.
 */

/** One regex for C++ and SQL comment text; game-data numbers (spell ids, ranks) never match. */
export const COMMENT_MARKER =
  /(?:[Ii]tems?|[Rr]uns?|[Pp]atch(?:es)?|[Ss]lice) #?[0-9]{2,4}(?:[^0-9]|$)|(?:[Rr]uns?|[Pp]arty|[Ss]lice) #?[0-9](?:[^0-9]|$)|[Pp]atch 0[0-9]{2,3}|(?:[Ii]tems?|[Rr]uns?|[Pp]atch(?:es)?|[Ss]lice)-[0-9]{1,4}(?:[^0-9]|$)|(?:^|[^#])#[0-9]{3,}|(?:^|[^A-Za-z0-9_])i[0-9]{3,4}(?:[^0-9]|$)|20[0-9][0-9]-[01][0-9]-[0-3][0-9]/g;

/**
 * The comment text of one line plus the block-comment state after it. String and character literals are
 * skipped, so a quoted `"item 1143"` or a filename such as `i1034` on a code line is not a comment.
 * @param {string} line
 * @param {"cpp"|"sql"} lang
 * @param {boolean} inBlock the line starts inside a block comment
 * @returns {{text: string, inBlock: boolean}}
 */
export function commentOfLine(line, lang, inBlock = false) {
  const parts = [];
  let i = 0;
  const n = line.length;
  if (!inBlock && lang === "cpp" && /^\s*\*(?!\/)/.test(line)) {
    // a continuation line whose opening delimiter is outside the scanned lines
    return { text: line, inBlock: !line.includes("*/") };
  }
  while (i < n) {
    if (inBlock) {
      const end = line.indexOf("*/", i);
      if (end < 0) {
        parts.push(line.slice(i));
        return { text: parts.join(" "), inBlock: true };
      }
      parts.push(line.slice(i, end));
      i = end + 2;
      inBlock = false;
      continue;
    }
    const c = line[i];
    if (c === '"' || (c === "'" && !(lang === "cpp" && i > 0 && /[A-Za-z0-9_]/.test(line[i - 1])))) {
      i++;
      while (i < n && line[i] !== c) i += line[i] === "\\" ? 2 : 1;
      i++;
      continue;
    }
    if (lang === "cpp" && c === "/" && line[i + 1] === "/") {
      parts.push(line.slice(i + 2));
      return { text: parts.join(" "), inBlock: false };
    }
    if (lang === "sql" && c === "-" && line[i + 1] === "-") {
      parts.push(line.slice(i + 2));
      return { text: parts.join(" "), inBlock: false };
    }
    if (c === "/" && line[i + 1] === "*") {
      inBlock = true;
      i += 2;
      continue;
    }
    i++;
  }
  return { text: parts.join(" "), inBlock };
}

/** Every marker in one comment text, trimmed of the neighbouring character the pattern consumed. */
export function markersInComment(text) {
  return [...text.matchAll(COMMENT_MARKER)].map((m) => m[0].trim().replace(/^[^A-Za-z0-9#]+|[^A-Za-z0-9]+$/g, ""));
}

/**
 * Every history marker in the comments of `text`, with its 1-based line.
 * @returns {{line: number, marker: string}[]}
 */
export function codeCommentHits(text, lang) {
  const out = [];
  let inBlock = false;
  text.split("\n").forEach((line, idx) => {
    const r = commentOfLine(line, lang, inBlock);
    inBlock = r.inBlock;
    for (const marker of markersInComment(r.text)) out.push({ line: idx + 1, marker });
  });
  return out;
}

/** Every history marker in the comments of `text`. */
export function codeCommentMarkers(text, lang) {
  return codeCommentHits(text, lang).map((h) => h.marker);
}

/** The language of a path, or undefined when comment markers are not checked there. */
export function commentLang(path) {
  if (/\.(?:cpp|h|hpp|inl)$/.test(path)) return "cpp";
  if (/(?:^|\/)sql\/updates\/.*\.sql$/.test(path)) return "sql";
  return undefined;
}

/**
 * The marked comment lines a unified diff ADDS. Block-comment state carries across consecutive added
 * lines of one hunk, so the body of an added multi-line comment is read as comment text.
 * @param {string} diff output of `git diff -U0`
 * @param {(path: string) => ("cpp"|"sql"|undefined)} langOf
 * @returns {{file: string, line: number, marker: string, text: string}[]}
 */
export function addedCommentHits(diff, langOf = commentLang) {
  // A line the same diff also removes is moved, not added: its comment is the original author's.
  const removed = new Set();
  for (const raw of diff.split("\n")) if (raw.startsWith("-") && !raw.startsWith("--- ")) removed.add(raw.slice(1).trim());
  const out = [];
  let file = "";
  let lang;
  let ln = 0;
  let prev = -2;
  let inBlock = false;
  for (const raw of diff.split("\n")) {
    if (raw.startsWith("+++ ")) {
      file = raw.slice(4).replace(/^b\//, "");
      lang = file === "/dev/null" ? undefined : langOf(file);
      continue;
    }
    if (raw.startsWith("--- ") || raw.startsWith("diff ")) continue;
    const h = /^@@ -\S+ \+(\d+)/.exec(raw);
    if (h) {
      ln = Number(h[1]);
      prev = -2;
      inBlock = false;
      continue;
    }
    if (!raw.startsWith("+") || !lang) continue;
    const line = raw.slice(1);
    if (ln !== prev + 1) inBlock = false;
    const r = commentOfLine(line, lang, inBlock);
    inBlock = r.inBlock;
    if (!removed.has(line.trim()))
      for (const marker of markersInComment(r.text)) out.push({ file, line: ln, marker, text: line.trim() });
    prev = ln;
    ln++;
  }
  return out;
}

/** The one-line rule a refusal quotes. */
export const COMMENT_RULE =
  "a code comment states what the code does or a reason the code cannot show, in present tense - no item/run/patch/slice number, date or incident; that history goes in the commit message";
