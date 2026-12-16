import { exec } from "herdr";

const CODE_CANDIDATES = [
  "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code",
  "/usr/local/bin/code",
  "/opt/homebrew/bin/code",
  "code",
];

let resolvedCodeBin = null;

async function resolveCodeBin() {
  if (resolvedCodeBin) return resolvedCodeBin;
  for (const candidate of CODE_CANDIDATES) {
    try {
      const r = await exec(candidate, ["--version"]);
      if (r && (r.code ?? r.exit_code) === 0) {
        resolvedCodeBin = candidate;
        return candidate;
      }
    } catch {
      // Try next candidate
    }
  }
  return "code";
}

function parseFileAndCoords(link, source) {
  let filePath = link?.path || null;
  let line = link?.line || null;
  let col = link?.column || null;
  const raw = typeof link?.raw === "string" ? link.raw.trim() : "";

  if (raw.startsWith("file://")) {
    const hashIdx = raw.indexOf("#");
    const uriPart = hashIdx >= 0 ? raw.slice(0, hashIdx) : raw;
    const frag = hashIdx >= 0 ? raw.slice(hashIdx + 1) : "";
    if (!filePath) {
      let stripped = uriPart.replace(/^file:\/\/(?:localhost)?/, "");
      try {
        filePath = decodeURIComponent(stripped);
      } catch {
        filePath = stripped;
      }
    }
    if (!line && frag) {
      const m = frag.match(/^L?(\d+)(?::(\d+))?/i);
      if (m) {
        line = Number(m[1]);
        if (m[2]) col = Number(m[2]);
      }
    }
  } else if (!filePath && raw) {
    const m = raw.match(/^([^:\s]+)(?::(\d+))?(?::(\d+))?/);
    if (m) {
      const candidate = m[1];
      if (candidate.startsWith("/")) {
        filePath = candidate;
      } else if (source?.cwd && candidate.includes("/")) {
        filePath = `${source.cwd.replace(/\/$/, "")}/${candidate}`;
      }
      if (!line && m[2]) line = Number(m[2]);
      if (!col && m[3]) col = Number(m[3]);
    }
  }

  return { filePath, line, col };
}

function parentDir(p) {
  const idx = p.lastIndexOf("/");
  return idx > 0 ? p.slice(0, idx) : "/";
}

async function detectWorkspaceRoot(filePath) {
  try {
    const r = await exec("git", ["-C", parentDir(filePath), "rev-parse", "--show-toplevel"]);
    const root = (r?.stdout || "").trim();
    if ((r?.code ?? r?.exit_code ?? 0) === 0 && root) return root;
  } catch {
    // Non-Git file (e.g., artifact or config)
  }
  return null;
}

export async function handleLink(click) {
  const { link, source } = click || {};
  if (source?.machine) return "pass";

  const { filePath, line, col } = parseFileAndCoords(link, source);
  if (!filePath || !filePath.startsWith("/")) return "pass";

  let gotoTarget = filePath;
  if (line) {
    gotoTarget = col ? `${filePath}:${line}:${col}` : `${filePath}:${line}`;
  }

  const workspaceRoot = await detectWorkspaceRoot(filePath);
  const args = workspaceRoot
    ? [workspaceRoot, "--goto", gotoTarget]
    : ["--goto", gotoTarget];

  const codeBin = await resolveCodeBin();
  await exec(codeBin, args);
  return "handled";
}
