// Ships as _worker.js in the zip for qr.unigroup.eg (Cloudflare Pages, company account).
// The links page is served from the zip. Published studio designs under /d/<name>/ are read from the studio
// server, so a new design shows on the company address without uploading anything again.
// Only reading is forwarded: the studio itself (login, upload, delete) stays on its own address.
const STUDIO = "https://qr.amrtop.online";
// a design, or the ping that lets the studio see that this address reaches it
const PUBLIC = /^\/d\/(?:_\/api\/ping$|[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?(?:\/|$))/;
const FORWARDED = ["accept", "accept-encoding", "if-modified-since", "if-none-match", "range", "user-agent"];

export default {
    async fetch(request, env) {
        const url = new URL(request.url);
        if (url.pathname !== "/d" && !url.pathname.startsWith("/d/")) return env.ASSETS.fetch(request);
        const studio = env.STUDIO_ORIGIN || STUDIO;
        if (url.pathname === "/d" || url.pathname === "/d/") return Response.redirect(studio + "/d/", 302);
        // an encoded slash or backslash could be decoded into another path further on
        if (!PUBLIC.test(url.pathname) || /%(2f|5c)/i.test(url.pathname)) return new Response("Not found", { status: 404 });
        if (request.method !== "GET" && request.method !== "HEAD")
            return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
        const headers = new Headers();
        for (const name of FORWARDED) if (request.headers.has(name)) headers.set(name, request.headers.get(name));
        // cookies are not forwarded; a redirect (for the missing last slash) is relative and passes through
        return fetch(studio + url.pathname + url.search, { method: request.method, headers, redirect: "manual" });
    },
};
