/** The fast-tier entry of code-comment-markers.ts: fixtures only, no trinitycore clone read. */
process.argv.push("--fixtures");
await import("./code-comment-markers.ts");
