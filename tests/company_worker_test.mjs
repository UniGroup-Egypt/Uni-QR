// The forwarder in front of qr.unigroup.eg. Run: node --test tests/company_worker_test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import worker from "../tools/company_worker.js";

const env = { ASSETS: { fetch: async () => new Response("asset") } };
let calls = [];
globalThis.fetch = async (url, init) => { calls.push({ url, ...init }); return new Response("studio"); };

async function ask(path, init) {
    calls = [];
    const response = await worker.fetch(new Request("https://qr.unigroup.eg" + path, init), env);
    return { status: response.status, body: await response.text(), location: response.headers.get("location") };
}

test("the links page comes from the zip", async () => {
    for (const path of ["/", "/iqibla/", "/iqibla/assets/logo.png", "/dx/"]) {
        assert.equal((await ask(path)).body, "asset", path);
        assert.equal(calls.length, 0, path);
    }
});

test("designs are read from the studio, with the scan marker and without cookies", async () => {
    for (const path of ["/d/menu/?s=qr", "/d/menu", "/d/my-menu/assets/a.png", "/d/_/api/ping"]) {
        assert.equal((await ask(path, { headers: { cookie: "a=1", accept: "text/html" } })).body, "studio", path);
        assert.equal(calls[0].url, "https://qr.amrtop.online" + path);
        assert.deepEqual([...calls[0].headers.keys()], ["accept"]);
        assert.equal(calls[0].redirect, "manual");
    }
});

test("the studio itself is not reachable through the company address", async () => {
    for (const path of ["/d/_/api/designs", "/d/_/api/login", "/d/_/api/me", "/d/_/studio.js", "/d/_/preview/abc/",
        "/d/menu/../_/api/designs", "/d/menu/%2e%2e/_/api/designs",
        "/d/menu/..%2f_/api/designs", "/d/menu/..%5C_/api/designs", "/d/_/api/ping/x", "/d/A/"]) {
        assert.equal((await ask(path)).status, 404, path);
        assert.equal(calls.length, 0, path);
    }
    for (const method of ["POST", "PUT", "DELETE", "PATCH"]) {
        assert.equal((await ask("/d/menu/", { method })).status, 405, method);
        assert.equal(calls.length, 0, method);
    }
});

test("/d/ leads to the studio", async () => {
    for (const path of ["/d", "/d/"]) {
        const got = await ask(path);
        assert.deepEqual([got.status, got.location], [302, "https://qr.amrtop.online/d/"], path);
    }
});

test("another studio address can be set", async () => {
    calls = [];
    await worker.fetch(new Request("https://qr.unigroup.eg/d/menu/"), { ...env, STUDIO_ORIGIN: "http://localhost:1" });
    assert.equal(calls[0].url, "http://localhost:1/d/menu/");
});
