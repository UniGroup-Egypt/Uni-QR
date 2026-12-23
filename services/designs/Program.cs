using System.Security.Claims;
using System.Text.Json;
using Designs;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.Mvc;

const long MaxBody = 30 * 1024 * 1024;
// A published design gets an opaque origin: its scripts cannot reach the studio, its cookie or its API.
const string DesignSandbox = "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-forms "
    + "allow-modals allow-downloads allow-top-navigation-by-user-activation allow-top-navigation-to-custom-protocols";
// The uploaded Python runs in this worker: it may only talk to the Pyodide CDN, never to this server.
const string WorkerPolicy = "default-src 'none'; script-src https://cdn.jsdelivr.net 'unsafe-eval' 'wasm-unsafe-eval'; "
    + "connect-src https://cdn.jsdelivr.net; worker-src 'none'";

// The administrator's commands work from any folder: they read the settings that sit next to the dll.
var builder = WebApplication.CreateBuilder(new WebApplicationOptions
{
    Args = args,
    ContentRootPath = args is ["set-password" or "publish", ..] ? AppContext.BaseDirectory : null,
});
var config = builder.Configuration;
var dataDir = Path.GetFullPath(Path.Combine(builder.Environment.ContentRootPath, config["DataDir"] ?? "../data"));
var studioDir = Path.Combine(builder.Environment.ContentRootPath, "wwwroot");
var companyUrl = (config["CompanyUrl"] ?? "").TrimEnd('/');
var studioPolicy = "default-src 'self'; script-src 'self' https://cdnjs.cloudflare.com; "
    + "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data: blob:; "
    + $"connect-src 'self' {companyUrl}; frame-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; "
    + "form-action 'self'; frame-ancestors 'none'";
Directory.CreateDirectory(dataDir);

// First setup and password reset, from an administrator's shell in the app folder:
//   echo <password> | dotnet Designs.dll set-password <user>
if (args is ["set-password", var newUser])
{
    var secret = Console.In.ReadLine()?.Trim('\uFEFF', ' ', '\r') ?? "";
    if (secret.Length is < 10 or > 200) { Console.Error.WriteLine("the password needs 10 to 200 characters"); return 2; }
    new Accounts(dataDir).Change(newUser.Trim().ToLowerInvariant(), secret);
    Console.WriteLine($"password set for {newUser} in {dataDir}");
    return 0;
}

// Publish a design that was built elsewhere (publish_design.py), from the same kind of shell:
//   dotnet Designs.dll publish <request.json> <slug> [--replace]
if (args is ["publish", var requestFile, var slug, .. var flags])
{
    var store = new Store(dataDir);
    try
    {
        var request = JsonSerializer.Deserialize<DraftRequest>(File.ReadAllBytes(requestFile), JsonSerializerOptions.Web)!;
        var (design, replaced) = store.Publish(store.CreateDraft(request), slug, flags is ["--replace"]);
        new Journal(dataDir).Write("server-shell", replaced ? "replace" : "publish", design.Slug);
        Console.WriteLine($"published {design.Slug} in {dataDir}");
        return 0;
    }
    catch (StoreException error)
    {
        Console.Error.WriteLine(error.Status == 409 && error.Message == "exists"
            ? $"{slug} is already published: add --replace" : error.Message);
        return error.Status == 409 ? 3 : 1;
    }
}

builder.WebHost.ConfigureKestrel(o => { o.Limits.MaxRequestBodySize = MaxBody; o.AddServerHeader = false; });
builder.Services.Configure<IISServerOptions>(o => o.MaxRequestBodySize = MaxBody);
builder.Services.AddSingleton(new Store(dataDir));
builder.Services.AddSingleton(new Accounts(dataDir));
builder.Services.AddSingleton(new Journal(dataDir));
builder.Services.AddSingleton<LoginThrottle>();
var protection = builder.Services.AddDataProtection().SetApplicationName("qrhtml-designs")
    .PersistKeysToFileSystem(new DirectoryInfo(Path.Combine(dataDir, "keys")));
if (OperatingSystem.IsWindows()) protection.ProtectKeysWithDpapi(protectToLocalMachine: true);

builder.Services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme).AddCookie(o =>
{
    o.Cookie.Name = "__Host-qrstudio";
    o.Cookie.Path = "/";
    o.Cookie.HttpOnly = true;
    o.Cookie.SameSite = SameSiteMode.Strict;
    o.Cookie.SecurePolicy = CookieSecurePolicy.Always;
    o.ExpireTimeSpan = TimeSpan.FromDays(3);
    o.Events.OnRedirectToLogin = c => { c.Response.StatusCode = 401; return Task.CompletedTask; };
    o.Events.OnRedirectToAccessDenied = c => { c.Response.StatusCode = 403; return Task.CompletedTask; };
    o.Events.OnValidatePrincipal = c =>
    {
        if (c.Principal?.FindFirstValue("stamp") != c.HttpContext.RequestServices.GetRequiredService<Accounts>().Stamp)
            c.RejectPrincipal();
        return Task.CompletedTask;
    };
});
builder.Services.AddAuthorization();

var app = builder.Build();

// IIS sets the path base itself; this is for running the service on its own.
if (config["PathBase"] is { Length: > 0 } pathBase) app.UsePathBase(pathBase);

app.Use(async (context, next) =>
{
    var request = context.Request;
    var response = context.Response;
    var reading = HttpMethods.IsGet(request.Method) || HttpMethods.IsHead(request.Method);
    if (request.Headers["X-Forwarded-Proto"] == "http")
    {
        if (!reading) { response.StatusCode = 403; return; }
        response.Redirect($"https://{request.Host}{request.PathBase}{request.Path}{request.QueryString}", permanent: true);
        return;
    }
    response.Headers.XContentTypeOptions = "nosniff";
    response.Headers["Referrer-Policy"] = "strict-origin-when-cross-origin";
    response.Headers.CacheControl = "no-store";

    // Writes must come from our own page: a custom header (no cross-site form can send it) and a matching Origin.
    if (!reading && request.Path.StartsWithSegments("/_/api"))
    {
        var origin = request.Headers.Origin.ToString();
        var sameOrigin = origin.Length == 0 || (Uri.TryCreate(origin, UriKind.Absolute, out var uri)
            && string.Equals(uri.Authority, request.Host.Value, StringComparison.OrdinalIgnoreCase));
        if (request.Headers["X-Studio"] != "1" || !sameOrigin) { response.StatusCode = 403; return; }
    }

    try { await next(); }
    catch (StoreException error)
    {
        response.StatusCode = error.Status;
        await response.WriteAsJsonAsync(new { error = error.Message });
    }
});
app.UseRouting();
app.UseAuthentication();
app.UseAuthorization();

string[] read = ["GET", "HEAD"];

// ---------------------------------------------------------------- API (contracts/designs-api.md)
var api = app.MapGroup("/_/api");

api.MapGet("/ping", (HttpContext context, Accounts accounts) =>
{
    context.Response.Headers.AccessControlAllowOrigin = "*";
    return Results.Json(new { service = "qrhtml-designs", instance = accounts.Instance });
});

api.MapGet("/me", (HttpContext context, Accounts accounts) => Results.Json(new
{
    user = context.User.Identity?.IsAuthenticated == true ? context.User.Identity.Name : null,
    instance = accounts.Instance,
    companyUrl,
}));

static Task SignIn(HttpContext context, string user, string stamp) =>
    context.SignInAsync(new ClaimsPrincipal(new ClaimsIdentity(
        [new Claim(ClaimTypes.Name, user), new Claim("stamp", stamp)], CookieAuthenticationDefaults.AuthenticationScheme)),
        new AuthenticationProperties { IsPersistent = true });

api.MapPost("/login", async (LoginRequest body, HttpContext context, Accounts accounts, LoginThrottle throttle, Journal log) =>
{
    var visitor = LoginThrottle.Visitor(context);
    var user = body.User ?? "";
    var password = body.Password ?? "";
    var tooMany = Results.Json(new { error = "محاولات كتير. استنى ربع ساعة وجرب تاني" }, statusCode: 429);
    if (!throttle.TryAttempt(visitor)) { log.Add(context, "login-blocked"); return tooMany; }
    if (password.Length > 200 || !await throttle.Hashing.WaitAsync(TimeSpan.FromSeconds(10))) return tooMany;
    bool ok;
    string stamp;
    try { ok = accounts.Verify(user, password, out stamp); }
    finally { throttle.Hashing.Release(); }
    if (!ok)
    {
        log.Add(context, "login-failed", user);
        return Results.Json(new { error = "اسم المستخدم أو كلمة المرور غلط" }, statusCode: 401);
    }
    throttle.Reset(visitor);
    log.Add(context, "login", user);
    await SignIn(context, user.Trim().ToLowerInvariant(), stamp);
    return Results.Json(new { });
}).WithMetadata(new RequestSizeLimitAttribute(4096));

api.MapPost("/logout", async (HttpContext context) =>
{
    await context.SignOutAsync();
    return Results.Json(new { });
});

var signedIn = api.MapGroup("").RequireAuthorization();

signedIn.MapPost("/password", async (PasswordRequest body, HttpContext context, Accounts accounts, LoginThrottle throttle, Journal log) =>
{
    var user = context.User.Identity!.Name!;
    if (!throttle.TryAttempt("password:" + user)) throw new StoreException(429, "محاولات كتير. استنى ربع ساعة");
    if (body.Next is not { Length: >= 10 and <= 200 }) throw new StoreException(400, "كلمة المرور الجديدة 10 حروف على الأقل");
    if (!accounts.Verify(user, body.Current ?? "", out _)) throw new StoreException(400, "كلمة المرور الحالية غلط");
    throttle.Reset("password:" + user);
    var stamp = accounts.Change(user, body.Next);
    log.Add(context, "password-changed", user);
    await SignIn(context, user, stamp);
    return Results.Json(new { });
});

signedIn.MapGet("/designs", (Store store) => Results.Json(store.List()
    .Select(d => new { d.Slug, d.Title, d.Script, d.Updated })));

signedIn.MapPost("/drafts", (DraftRequest body, Store store) =>
{
    var id = store.CreateDraft(body);
    return Results.Json(new { id, preview = $"_/preview/{id}/" });
});

signedIn.MapPost("/publish", (PublishRequest body, HttpContext context, Store store, Journal log) =>
{
    var (design, replaced) = store.Publish(body.Draft, body.Slug, body.Replace);
    log.Add(context, replaced ? "replace" : "publish", design.Slug);
    return Results.Json(new { design.Slug, replaced });
});

signedIn.MapDelete("/designs/{slug}", (string slug, HttpContext context, Store store, Journal log) =>
{
    if (!store.Delete(slug)) return Results.NotFound();
    log.Add(context, "delete", slug);
    return Results.Json(new { });
});

signedIn.MapGet("/designs/{slug}/script", (string slug, Store store) =>
    store.ScriptPath(slug) is { } file && File.Exists(file)
        ? TypedResults.PhysicalFile(file, "text/x-python; charset=utf-8", slug + ".py")
        : (IResult)TypedResults.NotFound());

// ---------------------------------------------------------------- studio page
IResult Studio(HttpContext context, string name, string type, string policy)
{
    context.Response.Headers.ContentSecurityPolicy = policy;
    context.Response.Headers.XFrameOptions = "DENY";
    var file = Path.Combine(studioDir, name);
    return File.Exists(file) ? TypedResults.PhysicalFile(file, type) : TypedResults.NotFound();
}

app.MapMethods("/", read, (HttpContext context) => context.Request.Path.HasValue
    ? Studio(context, "index.html", "text/html; charset=utf-8", studioPolicy)
    : Results.Redirect(context.Request.PathBase + "/" + context.Request.QueryString));

var assets = new Dictionary<string, (string Type, string Policy)>
{
    ["studio.js"] = ("text/javascript; charset=utf-8", studioPolicy),
    ["studio.css"] = ("text/css; charset=utf-8", studioPolicy),
    ["worker.js"] = ("text/javascript; charset=utf-8", WorkerPolicy),
    ["design_runner.py"] = ("text/x-python; charset=utf-8", studioPolicy),
    ["examples/iqibla.py"] = ("text/x-python; charset=utf-8", studioPolicy),
};
app.MapMethods("/_/{**name}", read, (string name, HttpContext context) =>
    assets.TryGetValue(name, out var asset) ? Studio(context, name, asset.Type, asset.Policy) : Results.NotFound());

// ---------------------------------------------------------------- designs
static IResult Page(HttpContext context, string? root, string path, bool preview)
{
    if (path.Length == 0 || path.EndsWith('/')) path += "index.html";
    if (root is null || !Names.IsSafePath(path) || Names.ContentType(path) is not { } type) return Results.NotFound();
    var file = Path.Combine(root, path.Replace('/', Path.DirectorySeparatorChar));
    if (!File.Exists(file)) return Results.NotFound();
    var headers = context.Response.Headers;
    // Only documents can run script. A sandboxed PDF would not open in Chrome, so other types are left alone.
    var ancestors = $"frame-ancestors {(preview ? "'self'" : "'none'")}";
    headers.ContentSecurityPolicy = type.StartsWith("text/html") || type == "image/svg+xml"
        ? $"{DesignSandbox}; {ancestors}" : ancestors;
    headers.XFrameOptions = preview ? "SAMEORIGIN" : "DENY";
    // An opaque origin needs CORS to load its own fonts and data files. Everything here is public.
    headers.AccessControlAllowOrigin = "*";
    // "no-cache" = ask again every time (304 if unchanged), so a replaced design shows at once. A max-age would be
    // stretched to hours for images and css by the Cloudflare browser cache setting.
    headers.CacheControl = preview ? "no-store" : "no-cache";
    if (preview) headers["X-Robots-Tag"] = "noindex";
    return TypedResults.PhysicalFile(file, type, enableRangeProcessing: true);
}

// A preview needs no login (a sandboxed frame sends no cookie); its 128-bit id is the key and it expires.
app.MapMethods("/_/preview/{id}/{**path}", read, (string id, string? path, HttpContext context, Store store) =>
    Page(context, store.PreviewDir(id), path ?? "", preview: true));

app.MapMethods("/{slug}/{**path}", read, (string slug, string? path, HttpContext context, Store store) =>
{
    var root = store.SiteDir(slug);
    if (root is not null && string.IsNullOrEmpty(path) && !context.Request.Path.Value!.EndsWith('/'))
        return Results.Redirect($"{context.Request.PathBase}/{slug}/{context.Request.QueryString}", permanent: false);
    return Page(context, root, path ?? "", preview: false);
});

app.Run();
return 0;

internal sealed record LoginRequest(string? User, string? Password);
internal sealed record PasswordRequest(string? Current, string? Next);
internal sealed record PublishRequest(string? Draft, string? Slug, bool Replace);
