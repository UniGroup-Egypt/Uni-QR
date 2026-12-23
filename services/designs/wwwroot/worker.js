// Runs one design script with Python in the browser (Pyodide). The server never executes uploads.
// The server sends this file with a Content-Security-Policy that only lets it reach the Pyodide CDN.
// Must stay a dynamic import(): a static one is checked against the studio page's policy, which does not
// (and should not) allow the CDN.
const python = import("https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs").then(cdn => cdn.loadPyodide());
python.then(() => postMessage({ ready: true }), error => postMessage({ fatal: String(error) }));

onmessage = async ({ data }) => {
    try {
        const py = await python;
        py.FS.mkdirTree("/design");
        py.FS.mkdirTree("/runner");
        for (const file of data.files) py.FS.writeFile("/design/" + file.name, file.bytes);
        py.FS.writeFile("/runner/design_runner.py", data.runner);
        const source = new TextDecoder().decode(data.files.find(f => f.name === data.script).bytes);
        // A syntax error is reported with its line by the runner, not here.
        try { await py.loadPackagesFromImports(source); } catch (error) { console.warn(error); }
        py.runPython("import sys; sys.path.append('/runner')");
        postMessage({ result: py.pyimport("design_runner").run_to_json("/design", data.script) });
    } catch (error) {
        postMessage({ fatal: String(error.message || error) });
    }
};
