import assert from "node:assert/strict";
import { after, test } from "node:test";
import { signSession } from "../lib/groq-session.mjs";
import { schedule } from "../api/schedule-expiry.mjs";
import { expireProject } from "../api/expire-project.mjs";

const workspace = "viralo-" + "a".repeat(32);
const project = "b".repeat(32);
const before = process.env.VIRALO_RETENTION_SECRET;
process.env.VIRALO_RETENTION_SECRET = "unit-test-secret";
after(() => {
  if (before === undefined) delete process.env.VIRALO_RETENTION_SECRET;
  else process.env.VIRALO_RETENTION_SECRET = before;
});
function request() {
  return {method:"POST", headers:{authorization:"Bearer " + signSession(workspace, "unit-test-secret"),
    "content-type":"application/json"}, body:{project, expiresAt:new Date(Date.now()+3600000).toISOString()}};
}
function response() {
  return {setHeader(){}, status(status){this.code=status; return this;}, json(data){this.data=data;}, end(){}};
}

test("a scoped session schedules one idempotent delayed purge without putting credentials on the queue", async () => {
  const req = request();
  req.body.workspace = "viralo-" + "f".repeat(32);
  const res = response();
  await schedule(req, res, async (topic, message, options) => {
    assert.equal(topic,"viralo-project-expiry");
    assert.deepEqual(message,{workspace,project});
    assert.ok(options.delaySeconds >= 3599 && options.delaySeconds <= 3600);
    assert.ok(options.retentionSeconds > options.delaySeconds);
    assert.equal(options.idempotencyKey, workspace + "-" + project);
  });
  assert.equal(res.code,202);
});

test("unauthorized and malformed requests cannot enqueue work", async () => {
  for (const [change, status] of [
    [r=>{r.headers.authorization="Bearer invalid";},401],
    [r=>{r.body.project="../wrong";},400],
    [r=>{r.body.expiresAt=new Date(Date.now()+86400000).toISOString();},400],
    [r=>{r.method="GET";},405],
  ]) {
    const req = request(), res = response();
    change(req);
    await schedule(req,res,()=>assert.fail("must not enqueue"));
    assert.equal(res.code,status);
  }
});

test("durable publish failure is reported before the upload starts", async () => {
  const res = response();
  await schedule(request(),res,async()=>{throw Error("unavailable");});
  assert.equal(res.code,503);
});

test("purge targets only the signed workspace and exact project and requires successful exit", async () => {
  const get = code => async options => {
    assert.deepEqual(options,{name:workspace});
    return {runCommand:async (cmd, args) => {
      assert.equal(cmd,"/vercel/runtimes/python/bin/python");
      assert.deepEqual(args,["/vercel/sandbox/project_retention.py","--purge",project]);
      return {exitCode:code};
    }};
  };
  await expireProject({workspace,project}, get(0));
  await assert.rejects(expireProject({workspace,project},get(1)), /retried/);
  await assert.rejects(expireProject({workspace,project:"../x"},()=>assert.fail()), /Invalid/);
});

test("missing sandbox is idempotent while authentication and connectivity errors retry", async () => {
  const fail = (status,code) => async()=>{throw Object.assign(new Error("sandbox"),{response:{status},json:{error:{code}}});};
  await expireProject({workspace,project},fail(404,"sandbox_not_found"));
  await assert.rejects(expireProject({workspace,project},fail(403,"forbidden")),/sandbox/);
  await assert.rejects(expireProject({workspace,project},fail(500,"unavailable")),/sandbox/);
});
