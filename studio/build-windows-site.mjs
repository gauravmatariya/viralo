import { cp, rename, rm } from "node:fs/promises";

// Clean previous build output, then copy public files.
// The packaged loopback app and the public download site have different home pages.
await rm("dist", { recursive: true, force: true });
await cp("public", "dist", { recursive: true });
await rename("dist/index.html", "dist/previous.html");
await cp("public/windows.html", "dist/index.html");
