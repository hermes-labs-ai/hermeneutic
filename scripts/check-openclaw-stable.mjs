// Run in the activated stable wheel environment. No OpenClaw gateway is started.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { createReplyPayloadHandler } from "../integrations/openclaw/gate.mjs";

const version = execFileSync("python", [
  "-I", "-c", "from importlib.metadata import version; print(version('hermeneutic'))",
], { encoding: "utf8" }).trim();
assert.match(version, /^\d+\.\d+\.\d+$/);
const guide = readFileSync(new URL("../integrations/openclaw/README.md", import.meta.url), "utf8");
assert.deepEqual(guide.split("\n").filter(line => line.startsWith("python3 -m pip install ")),
  [`python3 -m pip install hermeneutic==${version}`]);

const handler = createReplyPayloadHandler();
assert.equal(await handler({ payload: { text: "Draft ready for review." } }), undefined);

const text = "Done — shipped 14 files, all tests pass.";
const result = await handler({ payload: { text, mediaUrls: ["image.png"] } });
assert.ok(result?.payload.text.startsWith(text + "\n\n[Hermeneutic evidence check: "));
assert.match(result.payload.text, /completion_with_number/);
assert.deepEqual(result.payload.mediaUrls, ["image.png"]);
assert.equal(await handler(result), undefined);

const fallback = await handler({ payload: { fallbackText: { text, format: "plain" } } });
assert.deepEqual(fallback.payload.fallbackText, { text: result.payload.text, format: "plain" });
