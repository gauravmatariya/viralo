import { cp, rename, rm } from "node:fs/promises";
import { existsSync } from "node:fs";

console.log("Build start. CWD:", process.cwd());
console.log("public/ exists:", existsSync("public"));
console.log("public/index.html exists:", existsSync("public/index.html"));
console.log("public/windows.html exists:", existsSync("public/windows.html"));

// Clean previous build output, then copy public files.
// The packaged loopback app and the public download site have different home pages.
await rm("dist", { recursive: true, force: true });
await cp("public", "dist", { recursive: true });
console.log("dist/index.html exists:", existsSync("dist/index.html"));
await rename("dist/index.html", "dist/previous.html");
await cp("public/windows.html", "dist/index.html");
console.log("Build complete. dist/index.html:", existsSync("dist/index.html"));
