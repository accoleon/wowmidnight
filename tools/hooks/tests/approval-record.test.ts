// item 664: the AskUserQuestion recorder keeps only answers to questions that name an item.
import { describe, expect, test } from "bun:test";
import { approvalsFrom, itemNamed } from "../approval-record.ts";

describe("approval-record", () => {
  test("item numbers", () => {
    expect(itemNamed("Item 664 run 7 is out of the queue. Approve it to land?")).toBe(664);
    expect(itemNamed("Approve #702?")).toBe(702);
    expect(itemNamed("How should the tooling fix be handled?")).toBeUndefined();
  });
  test("answers from tool_input.answers and from the response text", () => {
    const a = approvalsFrom({ session_id: "s", tool_input: { answers: { "Approve item 664?": "Approve, reap" , "Which color?": "red" } } });
    expect(a.map((r) => [r.item, r.answer])).toEqual([[664, "Approve, reap"]]);
    const b = approvalsFrom({ session_id: "s", tool_input: {}, tool_response: 'User answered: "Land item 12?"="Approve (Recommended)", "x?"="y".' });
    expect(b.map((r) => [r.item, r.answer, r.session_id])).toEqual([[12, "Approve (Recommended)", "s"]]);
  });
});
