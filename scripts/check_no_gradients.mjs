#!/usr/bin/env node
import { readdirSync, readFileSync, statSync } from "node:fs";
import { extname, join, relative } from "node:path";

const ROOT = process.cwd();
const SCAN_DIRS = [join(ROOT, "apps", "web", "src")];
const ALLOWED_EXTS = new Set([".ts", ".tsx", ".js", ".jsx", ".mjs", ".css", ".scss", ".mdx"]);
const FORBIDDEN_PATTERNS = [
  /linear-gradient/i,
  /radial-gradient/i,
  /conic-gradient/i,
  /bg-gradient/i,
];

function walk(dir, files = []) {
  try {
    for (const entry of readdirSync(dir)) {
      if (entry === "node_modules" || entry === ".next") continue;
      const fullPath = join(dir, entry);
      const st = statSync(fullPath);
      if (st.isDirectory()) {
        walk(fullPath, files);
      } else if (ALLOWED_EXTS.has(extname(entry))) {
        files.push(fullPath);
      }
    }
  } catch (err) {
    if (err.code !== "ENOENT") throw err;
  }
  return files;
}

const violations = [];
for (const dir of SCAN_DIRS) {
  for (const file of walk(dir)) {
    const content = readFileSync(file, "utf8");
    const lines = content.split(/\r?\n/);
    lines.forEach((line, idx) => {
      for (const pattern of FORBIDDEN_PATTERNS) {
        if (pattern.test(line)) {
          violations.push({
            file: relative(ROOT, file).replace(/\\/g, "/"),
            line: idx + 1,
            pattern: pattern.source,
            text: line.trim(),
          });
        }
      }
    });
  }
}

if (violations.length > 0) {
  console.error("Gradient ban check FAILED. Gradients are forbidden in SkyGuard UI:");
  for (const v of violations) {
    console.error(`  ${v.file}:${v.line} [${v.pattern}] -> ${v.text}`);
  }
  process.exit(1);
}

console.log("Gradient ban check passed (0 violations in apps/web/src).");
