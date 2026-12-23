using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Designs;

/// <summary>The one studio account, kept as a PBKDF2 hash in data/auth.json.</summary>
public sealed class Accounts
{
    private const int Iterations = 600_000;
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { WriteIndented = true };
    private readonly string _file;
    private readonly Lock _write = new();

    private sealed record Account(string User, string Hash, string Stamp);

    /// <summary>Random id of this installation, so the studio can tell whether another address reaches it.</summary>
    public string Instance { get; }

    public Accounts(string dataDir)
    {
        _file = Path.Combine(dataDir, "auth.json");
        var instance = Path.Combine(dataDir, "instance.txt");
        if (!File.Exists(instance)) File.WriteAllText(instance, Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(8)));
        Instance = File.ReadAllText(instance).Trim();
    }

    /// <summary>Changes with the password, which ends every other session.</summary>
    public string? Stamp => Load()?.Stamp;

    public bool Verify(string user, string password, out string stamp)
    {
        var account = Load();
        stamp = account?.Stamp ?? "";
        if (account is null) return false;
        var passwordOk = Matches(password, account.Hash);
        return passwordOk && string.Equals(user.Trim(), account.User, StringComparison.OrdinalIgnoreCase);
    }

    public string Change(string user, string password)
    {
        lock (_write)
        {
            var salt = RandomNumberGenerator.GetBytes(16);
            var hash = $"pbkdf2-sha256${Iterations}${Convert.ToBase64String(salt)}${Convert.ToBase64String(Derive(password, salt, Iterations))}";
            var account = new Account(user, hash, Convert.ToHexStringLower(RandomNumberGenerator.GetBytes(12)));
            File.WriteAllBytes(_file + ".tmp", JsonSerializer.SerializeToUtf8Bytes(account, Json));
            File.Move(_file + ".tmp", _file, overwrite: true);
            return account.Stamp;
        }
    }

    private Account? Load() =>
        File.Exists(_file) ? JsonSerializer.Deserialize<Account>(File.ReadAllBytes(_file), Json) : null;

    private static bool Matches(string password, string stored)
    {
        var parts = stored.Split('$');
        if (parts is not ["pbkdf2-sha256", var rounds, var salt, var hash]) return false;
        return CryptographicOperations.FixedTimeEquals(
            Derive(password, Convert.FromBase64String(salt), int.Parse(rounds)), Convert.FromBase64String(hash));
    }

    private static byte[] Derive(string password, byte[] salt, int iterations) =>
        Rfc2898DeriveBytes.Pbkdf2(Encoding.UTF8.GetBytes(password), salt, iterations, HashAlgorithmName.SHA256, 32);
}

/// <summary>At most 8 login attempts per visitor per 15 minutes, and 2 password hashes at a time.</summary>
public sealed class LoginThrottle
{
    private const int Limit = 8;
    private static readonly TimeSpan Window = TimeSpan.FromMinutes(15);
    private readonly ConcurrentDictionary<string, List<DateTimeOffset>> _attempts = new();

    public SemaphoreSlim Hashing { get; } = new(2);

    /// <summary>Counts the attempt before the password is checked, so parallel guesses cannot slip past.</summary>
    public bool TryAttempt(string visitor)
    {
        var now = DateTimeOffset.UtcNow;
        if (_attempts.Count > 5000)
            foreach (var (key, old) in _attempts)
                lock (old)
                    if (old.All(t => now - t > Window)) _attempts.TryRemove(key, out _);
        var list = _attempts.GetOrAdd(Key(visitor), _ => []);
        lock (list)
        {
            list.RemoveAll(t => now - t > Window);
            if (list.Count >= Limit) return false;
            list.Add(now);
            return true;
        }
    }

    public void Reset(string visitor) => _attempts.TryRemove(Key(visitor), out _);

    // One IPv6 customer owns a whole /64 and can change address at will, so it counts as one visitor.
    private static string Key(string visitor)
    {
        if (!IPAddress.TryParse(visitor, out var ip) || ip.AddressFamily != AddressFamily.InterNetworkV6 || ip.IsIPv4MappedToIPv6)
            return visitor;
        var bytes = ip.GetAddressBytes();
        Array.Clear(bytes, 8, 8);
        return new IPAddress(bytes) + "/64";
    }

    /// <summary>The site only listens on 127.0.0.1, so there the caller is the tunnel and it names the visitor.</summary>
    public static string Visitor(HttpContext context)
    {
        var remote = context.Connection.RemoteIpAddress;
        var forwarded = context.Request.Headers["CF-Connecting-IP"].ToString();
        if ((remote is null || IPAddress.IsLoopback(remote)) && forwarded.Length is > 0 and <= 45) return forwarded;
        return remote?.ToString() ?? "unknown";
    }
}

/// <summary>One line per login, publish and delete in data/studio.log.</summary>
public sealed class Journal(string dataDir)
{
    private readonly Lock _write = new();

    public void Add(HttpContext context, string action, string detail = "") =>
        Write(LoginThrottle.Visitor(context), action, detail);

    public void Write(string who, string action, string detail = "")
    {
        var clean = new string(detail.Where(c => !char.IsControl(c)).Take(80).ToArray());
        lock (_write)
            File.AppendAllText(Path.Combine(dataDir, "studio.log"),
                $"{DateTime.UtcNow:O} {who} {action} {clean}\n");
    }
}
