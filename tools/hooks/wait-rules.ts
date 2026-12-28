/**
 * wait-rules - refuses an `until`/`while` loop that waits on a process pattern (`pgrep -f`, `pkill -0 -f`,
 * `ps | grep`), called by `claude-pretooluse.ts` for every session. The shell running the loop carries the
 * whole command on its own command line, so a pattern that matches the command text matches that shell and
 * the loop never ends. Allowed: a pattern that does not match the command (`[g]it commit`), a loop under
 * `timeout N <shell>`, `pgrep -x`, and any `pgrep` outside a `while`/`until` loop.
 */

/** A simple command: its words (quotes removed), the command piped into it, and whether `timeout` bounds it. */
type Cmd = { argv: string[]; from?: Cmd; bounded: boolean };

const SHELL = /^(?:.*\/)?(?:bash|sh|zsh)$/;

/** The simple commands of a shell text in reading order, those of `$(…)`, backticks and `bash -c` included. */
function parse(text: string, out: Cmd[], bounded: boolean): void {
  let i = 0;
  let heredocs: { word: string; owner: Cmd }[] = [];

  /** Reads commands up to the unmatched `close` character (or the end of the text). */
  const list = (close: string): void => {
    let cmd: Cmd = { argv: [], bounded };
    let listed = false;
    let word: string | undefined;
    let redirect = false;
    let depth = 0;
    // The command takes its place before the commands of its substitutions.
    const add = (s: string): void => {
      if (!listed) out.push(cmd);
      listed = true;
      word = (word ?? "") + s;
    };
    const endWord = (): void => {
      if (word === undefined) return;
      if (redirect) redirect = false;
      else cmd.argv.push(word);
      word = undefined;
    };
    const endCmd = (pipe = false): void => {
      endWord();
      runNested(cmd);
      cmd = { argv: [], bounded, from: pipe ? cmd : undefined };
      listed = false;
      redirect = false;
    };
    const substitution = (end: string): void => {
      add("$");
      const outer = word!;
      list(end);
      word = outer;
    };

    while (i < text.length) {
      const c = text[i]!;
      if (c === close && depth === 0) {
        i++;
        break;
      }
      if (c === "\\") {
        if (text[i + 1] !== "\n") add(text[i + 1] ?? "");
        i += 2;
      } else if (c === "'") {
        const j = text.indexOf("'", i + 1);
        const end = j < 0 ? text.length : j;
        add(text.slice(i + 1, end));
        i = end + 1;
      } else if (c === '"') {
        i++;
        add("");
        while (i < text.length && text[i] !== '"') {
          if (text[i] === "\\" && /["\\$`\n]/.test(text[i + 1] ?? "")) {
            if (text[i + 1] !== "\n") add(text[i + 1]!);
            i += 2;
          } else if (text.startsWith("$(", i) && text[i + 2] !== "(") {
            i += 2;
            substitution(")");
          } else if (text[i] === "`") {
            i++;
            substitution("`");
          } else add(text[i++]!);
        }
        i++;
      } else if (text.startsWith("$(", i) && text[i + 2] !== "(") {
        i += 2;
        substitution(")");
      } else if (c === "`") {
        i++;
        substitution("`");
      } else if (c === "#" && word === undefined) {
        while (i < text.length && text[i] !== "\n") i++;
      } else if (text.startsWith("<<<", i)) {
        endWord();
        redirect = true;
        i += 3;
      } else if (text.startsWith("<<", i)) {
        const m = /^<<-?[ \t]*(['"]?)\\?(\w+)\1/.exec(text.slice(i));
        if (m) heredocs.push({ word: m[2]!, owner: cmd });
        endWord();
        i += m ? m[0].length : 2;
      } else if (c === "<" || c === ">" || (c === "&" && text[i + 1] === ">")) {
        if (word !== undefined && /^\d+$/.test(word)) word = undefined;
        endWord();
        redirect = true;
        i += /^(?:&>>?|>>|>&|>\||<&|<>|[<>])/.exec(text.slice(i))![0].length;
      } else if (c === "\n") {
        endCmd();
        i++;
        for (const h of heredocs) {
          const rest = text.slice(i);
          const t = new RegExp(`^[ \\t]*${h.word}[ \\t]*$`, "m").exec(rest);
          const body = t ? rest.slice(0, t.index) : rest;
          i += t ? t.index + t[0].length : rest.length;
          // A heredoc body is data unless a shell reads it.
          if (h.owner.argv.some((w) => SHELL.test(w) || w === "eval" || w === "source" || w === ".")) parse(body, out, h.owner.bounded || h.owner.argv.includes("timeout"));
        }
        heredocs = [];
      } else if (c === "|") {
        const or = text[i + 1] === "|";
        endCmd(!or);
        i += or || text[i + 1] === "&" ? 2 : 1;
      } else if (c === ";" || c === "&") {
        endCmd();
        i++;
      } else if (c === "(" || c === ")") {
        depth += c === "(" ? 1 : -1;
        endCmd();
        i++;
      } else if (c === " " || c === "\t") {
        endWord();
        i++;
      } else {
        add(c);
        i++;
      }
    }
    endCmd();
  };

  /** The script of a `bash -c '…'` or `eval '…'` runs, under the `timeout` in front of it if there is one. */
  const runNested = (cmd: Cmd): void => {
    const a = cmd.argv;
    if (a[0] === "echo" || a[0] === "printf") return;
    const at = a.findIndex((w) => SHELL.test(w) || w === "eval");
    if (at < 0) return;
    const limited = cmd.bounded || a.slice(0, at).some((w) => /(?:^|\/)timeout$/.test(w));
    if (a[at] === "eval") return parse(a.slice(at + 1).join(" "), out, limited);
    const flag = a.findIndex((w, n) => n > at && /^-[a-zA-Z]*c$/.test(w));
    if (flag > 0 && a[flag + 1] !== undefined) parse(a[flag + 1]!, out, limited);
  };

  list("");
}

const KEYWORD = /^(?:while|until|if|then|elif|else|do|done|for|time|!|\{|\})$/;
const PREFIX = /^(?:sudo|command|env|nohup|exec|timeout|-\S+|\d+(?:\.\d+)?[smhd]?|\w+=.*)$/;

/** A command without its leading keywords and prefixes (`! timeout 5 pgrep …` -> `pgrep …`). */
function bare(argv: string[]): string[] {
  let n = 0;
  while (n < argv.length && (KEYWORD.test(argv[n]!) || PREFIX.test(argv[n]!))) n++;
  return argv.slice(n);
}

const name = (w: string | undefined): string => (w ?? "").replace(/^.*\//, "");

type Pattern = { text: string; shown: string; fixed?: boolean; basic?: boolean; ignoreCase?: boolean };

/** The pattern a `pgrep -f` / `pkill -0 -f` looks up in full command lines. */
function pgrepPattern(argv: string[]): Pattern | undefined {
  const tool = name(argv[0]);
  if (tool !== "pgrep" && tool !== "pkill") return undefined;
  let full = false, exact = false, zero = false, ignoreCase = false;
  let pattern: string | undefined;
  for (let n = 1; n < argv.length; n++) {
    const w = argv[n]!;
    if (pattern !== undefined) break;
    if (w === "--") pattern = argv[n + 1];
    else if (w === "--full") full = true;
    else if (w === "--exact") exact = true;
    else if (w === "--signal") zero = argv[++n] === "0";
    else if (w === "-0") zero = true;
    else if (/^-[a-zA-Z]+$/.test(w)) {
      full ||= w.includes("f");
      exact ||= w.includes("x");
      ignoreCase ||= w.includes("i");
      if (/[dFgGPstuUrO]$/.test(w)) n++; // the option's argument
    } else if (!w.startsWith("-")) pattern = w;
  }
  if (!full || exact || pattern === undefined || (tool === "pkill" && !zero)) return undefined;
  return { text: pattern, shown: `${tool} -f '${pattern}'`, ignoreCase };
}

/** The pattern of a `grep` whose pipeline starts at a `ps` that lists processes rather than one pid. */
function psGrepPattern(cmd: Cmd): Pattern | undefined {
  const argv = bare(cmd.argv);
  const tool = name(argv[0]);
  if (!/^(?:grep|egrep|fgrep|rg)$/.test(tool)) return undefined;
  let ps: string[] | undefined;
  for (let c = cmd.from; c; c = c.from) if (name(bare(c.argv)[0]) === "ps") ps = bare(c.argv);
  if (!ps || ps.some((w) => /^(?:-[a-zA-Z]*[pqC]|--(?:pid|ppid|quick-pid)(?:=.*)?|\d+)$/.test(w))) return undefined;
  const flags = argv.filter((w) => /^-[a-zA-Z]+$/.test(w)).join("");
  if (/[vx]/.test(flags)) return undefined;
  const e = argv.indexOf("-e");
  const text = e > 0 ? argv[e + 1] : argv.slice(1).find((w) => !w.startsWith("-"));
  if (text === undefined) return undefined;
  return {
    text,
    shown: `ps | grep '${text}'`,
    fixed: tool === "fgrep" || flags.includes("F"),
    basic: tool === "grep" && !/[EP]/.test(flags),
    ignoreCase: flags.includes("i"),
  };
}

/** Whether the pattern finds itself in the command text; a pattern the hook cannot evaluate counts as found. */
function matchesItself(p: Pattern, command: string): boolean {
  if (/\$[\w{(]|^\$$/.test(p.text)) return true;
  if (p.fixed) return p.ignoreCase ? command.toLowerCase().includes(p.text.toLowerCase()) : command.includes(p.text);
  const source = p.basic ? p.text.replace(/\\([|(){}+?])/g, "$1") : p.text;
  try {
    return new RegExp(source, p.ignoreCase ? "i" : "").test(command);
  } catch {
    return true;
  }
}

type Loop = { waits: boolean; inCondition: boolean; condition?: string; body?: string; exits: boolean };

/**
 * The refusal for a `while`/`until` loop whose condition, or whose body with a `break`/`exit`/`return`, reads a
 * process pattern that matches the command's own text.
 */
export function selfMatchingWaitRefusal(command: string): string | undefined {
  const cmds: Cmd[] = [];
  parse(command, cmds, false);
  const loops: Loop[] = [];
  for (const cmd of cmds) {
    for (const w of cmd.argv) {
      if (!KEYWORD.test(w)) break;
      if (w === "while" || w === "until") loops.push({ waits: !cmd.bounded, inCondition: true, exits: false });
      else if (w === "for") loops.push({ waits: false, inCondition: false, exits: false });
      else if (w === "do" && loops.length) loops[loops.length - 1]!.inCondition = false;
      else if (w === "done") {
        const l = loops.pop();
        const found = l?.waits ? (l.condition ?? (l.exits ? l.body : undefined)) : undefined;
        if (found)
          return `wait-guard: this loop waits on \`${found}\`, which matches the waiting shell's own command line, so it never ends. Run the command itself with run_in_background (its end notifies), or wait on its pid with \`tail --pid=PID -f /dev/null\`.`;
      }
    }
    const argv = bare(cmd.argv);
    if (/^(?:break|exit|return)$/.test(argv[0] ?? "")) for (const l of loops) l.exits = true;
    const p = pgrepPattern(argv) ?? psGrepPattern(cmd);
    if (!p || !matchesItself(p, command)) continue;
    for (const l of loops) {
      if (l.inCondition) l.condition = p.shown;
      else l.body = p.shown;
    }
  }
  return undefined;
}
