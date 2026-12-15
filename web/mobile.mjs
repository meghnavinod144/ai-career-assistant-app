// Puts the current design into the Android and iPhone projects.
// Use: CAREER_SERVER=https://your-app.example npm run mobile
import { execFileSync } from "node:child_process";

const server = (process.env.CAREER_SERVER || "").replace(/\/+$/, "");
if (!/^https:\/\/[^/]+$/.test(server)) {
  console.error("Set CAREER_SERVER to the app's online address, starting with https://");
  process.exit(1);
}
const run = (tool, args) => execFileSync("npx", [tool, ...args], { stdio: "inherit", env: { ...process.env, VITE_SERVER: server } });
run("vite", ["build"]);
run("cap", ["sync"]);
