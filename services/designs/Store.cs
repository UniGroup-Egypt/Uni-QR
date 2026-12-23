using System.Security.Cryptography;
using System.Text.Json;

namespace Designs;

public sealed record Upload(string? Name, string? Data);

public sealed record DraftRequest(Upload? Script, List<Upload>? Inputs, List<Upload>? Files, string? Title);

public sealed class Design
{
    public string Slug { get; set; } = "";
    public string Title { get; set; } = "";
    public string Current { get; set; } = "";
    public string Script { get; set; } = "";
    public DateTimeOffset Created { get; set; }
    public DateTimeOffset Updated { get; set; }
    public List<string> Versions { get; set; } = [];
}

public sealed class StoreException(int status, string message) : Exception(message)
{
    public int Status => status;
}

/// <summary>
/// Designs on disk. A published version is a folder that is written once and never changed; publishing
/// writes a new folder and then swaps one small json file, so a visitor never sees half a design.
/// </summary>
public sealed class Store
{
    private const int MaxFiles = 50, KeepVersions = 10, MaxDrafts = 20, MaxDesigns = 300;
    private const long MaxBytes = 10 * 1024 * 1024;
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { WriteIndented = true };

    private readonly string _designs, _drafts;
    private readonly Lock _write = new();

    private sealed record Draft(string Title, string Script);

    public Store(string dataDir)
    {
        _designs = Directory.CreateDirectory(Path.Combine(dataDir, "designs")).FullName;
        _drafts = Directory.CreateDirectory(Path.Combine(dataDir, "drafts")).FullName;
    }

    public IReadOnlyList<Design> List() =>
        Directory.EnumerateDirectories(_designs)
            .Select(d => Find(Path.GetFileName(d)))
            .OfType<Design>()
            .OrderByDescending(d => d.Updated)
            .ToList();

    public Design? Find(string slug)
    {
        if (!Names.IsSlug(slug)) return null;
        var file = Path.Combine(_designs, slug, "design.json");
        return File.Exists(file) ? Read<Design>(file) : null;
    }

    public string? SiteDir(string slug) =>
        Find(slug) is { } design ? Path.Combine(_designs, design.Slug, design.Current, "site") : null;

    public string? ScriptPath(string slug) =>
        Find(slug) is { } design ? Path.Combine(_designs, design.Slug, design.Current, "source", design.Script) : null;

    public string? PreviewDir(string id) =>
        IsDraftId(id) && File.Exists(Path.Combine(_drafts, id, "draft.json")) ? Path.Combine(_drafts, id, "site") : null;

    public string CreateDraft(DraftRequest request)
    {
        var script = request.Script?.Name;
        if (script is null || script.Contains('/') || !Names.IsSafePath(script) || !script.EndsWith(".py", StringComparison.OrdinalIgnoreCase))
            throw new StoreException(400, "اسم ملف السكربت مش مسموح");

        var site = Decode(request.Files, publishable: true);
        if (!site.TryGetValue("index.html", out var page) || page.Length == 0)
            throw new StoreException(400, "التصميم لازم يكون فيه index.html");
        var source = Decode([.. request.Inputs ?? [], request.Script!], publishable: false);

        var id = Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(16));
        var title = new string((request.Title ?? "").Where(c => !char.IsControl(c)).Take(120).ToArray()).Trim();
        lock (_write)
        {
            PruneDrafts();
            var root = Path.Combine(_drafts, id);
            WriteAll(Path.Combine(root, "site"), site);
            WriteAll(Path.Combine(root, "source"), source);
            Save(Path.Combine(root, "draft.json"), new Draft(title, script));
        }
        return id;
    }

    public (Design Design, bool Replaced) Publish(string? draftId, string? slug, bool replace)
    {
        if (!Names.IsSlug(slug))
            throw new StoreException(400, "الاسم في اللينك: حروف إنجليزي صغيرة وأرقام وشرطة (-) بس، لحد 40 حرف");
        lock (_write)
        {
            if (draftId is null || PreviewDir(draftId) is null)
                throw new StoreException(404, "المعاينة انتهت، ارفع الملف تاني");
            var draftRoot = Path.Combine(_drafts, draftId);
            var draft = Read<Draft>(Path.Combine(draftRoot, "draft.json"))!;

            var existing = Find(slug!);
            if (existing is not null && !replace) throw new StoreException(409, "exists");
            if (existing is null && List().Count >= MaxDesigns) throw new StoreException(409, "وصلت لأقصى عدد تصاميم");

            var now = DateTimeOffset.UtcNow;
            var version = $"{now:yyyyMMdd-HHmmss}-{Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(3))}";
            var root = Path.Combine(_designs, slug!);
            Copy(draftRoot, Path.Combine(root, version));

            var design = existing ?? new Design { Slug = slug!, Created = now };
            design.Title = draft.Title.Length > 0 ? draft.Title : slug!;
            design.Script = draft.Script;
            design.Current = version;
            design.Updated = now;
            design.Versions.Add(version);
            var old = design.Versions.SkipLast(KeepVersions).ToList();
            design.Versions.RemoveRange(0, old.Count);
            Save(Path.Combine(root, "design.json"), design);

            foreach (var gone in old) TryDelete(Path.Combine(root, gone));
            TryDelete(draftRoot);
            return (design, existing is not null);
        }
    }

    /// <summary>Takes a design offline. Its files stay on disk so it can be recovered by hand.</summary>
    public bool Delete(string slug)
    {
        lock (_write)
        {
            if (Find(slug) is null) return false;
            var root = Path.Combine(_designs, slug);
            File.Move(Path.Combine(root, "design.json"), Path.Combine(root, $"deleted-{DateTime.UtcNow:yyyyMMdd-HHmmssfff}.json"));
            return true;
        }
    }

    private static Dictionary<string, byte[]> Decode(List<Upload>? uploads, bool publishable)
    {
        if (uploads is null || uploads.Count == 0 || uploads.Count > MaxFiles + 1)
            throw new StoreException(400, $"عدد الملفات لازم يكون من 1 لـ {MaxFiles}");
        var files = new Dictionary<string, byte[]>(StringComparer.OrdinalIgnoreCase);
        long total = 0;
        foreach (var upload in uploads)
        {
            if (upload?.Name is not { } name || !Names.IsSafePath(name) || (publishable && Names.ContentType(name) is null))
                throw new StoreException(400, $"ملف غير مسموح: {upload?.Name}");
            byte[] data;
            try { data = Convert.FromBase64String(upload.Data ?? ""); }
            catch (FormatException) { throw new StoreException(400, $"ملف تالف: {name}"); }
            total += data.Length;
            if (total > MaxBytes) throw new StoreException(413, "الملفات أكبر من 10 ميجا");
            if (!files.TryAdd(name, data)) throw new StoreException(400, $"ملف متكرر: {name}");
        }
        if (files.Keys.Any(name => files.Keys.Any(other => other.StartsWith(name + "/", StringComparison.OrdinalIgnoreCase))))
            throw new StoreException(400, "فيه ملف ومجلد بنفس الاسم");
        return files;
    }

    private static bool IsDraftId(string id) => id.Length == 32 && id.All(char.IsAsciiHexDigitLower);

    private void PruneDrafts()
    {
        var drafts = new DirectoryInfo(_drafts).GetDirectories().OrderByDescending(d => d.CreationTimeUtc).ToList();
        for (var i = 0; i < drafts.Count; i++)
            if (i >= MaxDrafts - 1 || drafts[i].CreationTimeUtc < DateTime.UtcNow.AddHours(-24))
                TryDelete(drafts[i].FullName);
    }

    private static void WriteAll(string root, Dictionary<string, byte[]> files)
    {
        foreach (var (name, data) in files)
        {
            var path = Path.Combine(root, name.Replace('/', Path.DirectorySeparatorChar));
            Directory.CreateDirectory(Path.GetDirectoryName(path)!);
            File.WriteAllBytes(path, data);
        }
    }

    private static void Copy(string from, string to)
    {
        foreach (var file in Directory.EnumerateFiles(from, "*", SearchOption.AllDirectories))
        {
            var target = Path.Combine(to, Path.GetRelativePath(from, file));
            Directory.CreateDirectory(Path.GetDirectoryName(target)!);
            File.Copy(file, target);
            // Copy keeps the draft's time, and visitors revalidate by date: a published file is dated now.
            File.SetLastWriteTimeUtc(target, DateTime.UtcNow);
        }
    }

    private static T? Read<T>(string file)
    {
        // A publish may be swapping the file at this very moment; Windows then refuses the open.
        for (var attempt = 0; ; attempt++)
        {
            try { return JsonSerializer.Deserialize<T>(File.ReadAllBytes(file), Json); }
            catch (Exception e) when (attempt < 5 && e is IOException or UnauthorizedAccessException) { Thread.Sleep(20); }
        }
    }

    private static void Save<T>(string file, T value)
    {
        var temp = file + ".tmp";
        File.WriteAllBytes(temp, JsonSerializer.SerializeToUtf8Bytes(value, Json));
        for (var attempt = 0; ; attempt++)
        {
            try { File.Move(temp, file, overwrite: true); return; }
            catch (Exception e) when (attempt < 10 && e is IOException or UnauthorizedAccessException) { Thread.Sleep(30); }
        }
    }

    private static void TryDelete(string folder)
    {
        try { Directory.Delete(folder, recursive: true); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { /* in use; the next prune takes it */ }
    }
}
