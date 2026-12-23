using System.Text.RegularExpressions;

namespace Designs;

/// <summary>What may be a slug or a file of a design. Mirrors check_name in wwwroot/design_runner.py.</summary>
public static partial class Names
{
    [GeneratedRegex(@"^[\p{L}\p{N}_][\p{L}\p{N}_ .()@,=\-]{0,80}\z")]
    private static partial Regex Segment();

    [GeneratedRegex(@"^[a-z0-9](?:[a-z0-9\-]{0,38}[a-z0-9])?\z")]
    private static partial Regex SlugPattern();

    private static readonly HashSet<string> Devices = new(
        new[] { "con", "prn", "aux", "nul" }.Concat(Enumerable.Range(0, 10).SelectMany(i => new[] { $"com{i}", $"lpt{i}" })),
        StringComparer.OrdinalIgnoreCase);

    // IIS refuses to serve these path segments.
    private static readonly HashSet<string> Hidden = new(StringComparer.OrdinalIgnoreCase)
    {
        "bin", "app_code", "app_data", "app_browsers", "app_globalresources", "app_localresources", "app_webreferences",
    };

    private static readonly Dictionary<string, string> Types = new(StringComparer.OrdinalIgnoreCase)
    {
        ["html"] = "text/html; charset=utf-8", ["css"] = "text/css; charset=utf-8",
        ["js"] = "text/javascript; charset=utf-8", ["json"] = "application/json; charset=utf-8",
        ["txt"] = "text/plain; charset=utf-8", ["png"] = "image/png", ["jpg"] = "image/jpeg",
        ["jpeg"] = "image/jpeg", ["webp"] = "image/webp", ["gif"] = "image/gif", ["svg"] = "image/svg+xml",
        ["ico"] = "image/x-icon", ["woff"] = "font/woff", ["woff2"] = "font/woff2", ["ttf"] = "font/ttf",
        ["pdf"] = "application/pdf", ["mp4"] = "video/mp4", ["webm"] = "video/webm", ["mp3"] = "audio/mpeg",
        ["vcf"] = "text/vcard; charset=utf-8",
    };

    public static bool IsSlug(string? slug) =>
        slug is not null && SlugPattern().IsMatch(slug) && !Devices.Contains(slug) && !Hidden.Contains(slug);

    public static bool IsSafePath(string? path)
    {
        if (string.IsNullOrEmpty(path)) return false;
        var parts = path.Split('/');
        return parts.Length <= 3 && parts.All(p =>
            Segment().IsMatch(p) && !p.EndsWith('.') && !p.EndsWith(' ')
            && !Devices.Contains(p.Split('.')[0]) && !Hidden.Contains(p));
    }

    public static string? ContentType(string path) =>
        Types.GetValueOrDefault(Path.GetExtension(path).TrimStart('.'));
}
