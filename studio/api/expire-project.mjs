import { QueueClient } from "@vercel/queue";
import { Sandbox } from "@vercel/sandbox";

export async function expireProject(message, getSandbox = options => Sandbox.get(options)) {
  const {workspace, project} = message || {};
  if (typeof workspace !== "string" || !/^viralo-[a-f0-9]{32}$/.test(workspace)
      || typeof project !== "string" || !/^[a-f0-9]{32}$/.test(project)) {
    throw new Error("Invalid project expiry message.");
  }
  let sandbox;
  try {
    sandbox = await getSandbox({name:workspace});
  } catch (error) {
    // Only a confirmed absent workspace has nothing left to purge.
    if (error?.response?.status === 404 && /^(?:sandbox_not_found|not_found)$/.test(error?.json?.error?.code)) return;
    throw error;
  }
  // runCommand resumes stopped persistent workspaces. Keep other jobs running.
  const result = await sandbox.runCommand("/vercel/runtimes/python/bin/python",
    ["/vercel/sandbox/project_retention.py", "--purge", project]);
  if (result.exitCode !== 0) throw new Error("Project cleanup must be retried.");
}

const queue = new QueueClient();
export default queue.handleNodeCallback(message => expireProject(message));
