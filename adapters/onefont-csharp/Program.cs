using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.Json;

namespace OneFontKit.Adapter;

/// <summary>The JSON Lines host: hello, run, bye (docs/adapter-protocol.md). It never sees an expectation.</summary>
internal static class Program
{
    private const int Protocol = 2;

    private static int Main()
    {
        Dictionary<string, IOperation> ops = typeof(Program).Assembly.GetTypes()
            .Where(t => !t.IsAbstract && typeof(IOperation).IsAssignableFrom(t))
            .Select(t => (IOperation)Activator.CreateInstance(t)!)
            .ToDictionary(o => o.Name, StringComparer.Ordinal);

        using Stream stdout = Console.OpenStandardOutput();
        using var stdin = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false), false, 1 << 16);
        string? line;
        while ((line = stdin.ReadLine()) is not null)
        {
            if (line.Length == 0)
            {
                continue;
            }

            byte[] reply;
            try
            {
                using JsonDocument doc = JsonDocument.Parse(line);
                JsonElement req = doc.RootElement;
                string type = req.GetProperty("type").GetString()!;
                if (type == "bye")
                {
                    return 0;
                }

                reply = type == "hello" ? Hello(ops.Keys.Concat(ops.Values.SelectMany(o => o.Capabilities))) : Run(ops, req);
            }
            catch (Exception e) when (e is JsonException or KeyNotFoundException or InvalidOperationException)
            {
                reply = Encoding.UTF8.GetBytes("{\"status\":\"crash\",\"detail\":\"bad request line\"}");
            }

            stdout.Write(reply);
            stdout.WriteByte((byte)'\n');
            stdout.Flush();
        }

        return 0;
    }

    private static byte[] Hello(IEnumerable<string> opNames)
    {
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms))
        {
            w.WriteStartObject();
            w.WriteString("type", "hello");
            w.WriteNumber("protocol", Protocol);
            w.WriteString("name", "onefont-csharp");
            w.WriteString("version", LibraryVersion());
            w.WriteString("language", "csharp");
            w.WriteStartArray("capabilities");
            foreach (string n in opNames.Order(StringComparer.Ordinal))
            {
                w.WriteStringValue(n);
            }

            w.WriteEndArray();
            w.WriteEndObject();
        }

        return ms.ToArray();
    }

    /// <summary>The version of the library package this adapter was restored with.</summary>
    private static string LibraryVersion()
    {
        string? v = typeof(OneFont.TextShaping).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion;
        if (v is null)
        {
            return "unknown";
        }

        int plus = v.IndexOf('+', StringComparison.Ordinal);
        return plus < 0 ? v : v[..plus];
    }

    private static byte[] Run(Dictionary<string, IOperation> ops, JsonElement req)
    {
        string id = req.GetProperty("id").GetString()!;
        string opName = req.GetProperty("op").GetString()!;
        try
        {
            if (!ops.TryGetValue(opName, out IOperation? op))
            {
                throw new UnsupportedCase($"operation {opName} is not implemented");
            }

            // The operation writes into a scratch buffer, so a failure half way leaves no partial answer.
            using var body = new MemoryStream();
            using (var bw = new Utf8JsonWriter(body))
            {
                bw.WriteStartObject();
                op.Run(new Request(req), bw);
                bw.WriteEndObject();
            }

            // Splice the body's members after the id.
            using var ms = new MemoryStream();
            ms.Write(Encoding.UTF8.GetBytes("{\"id\":" + JsonSerializer.Serialize(id) + ","));
            byte[] b = body.ToArray();
            ms.Write(b, 1, b.Length - 1);
            return ms.ToArray();
        }
        catch (UnsupportedCase e)
        {
            return Fail(id, "unsupported", "reason", e.Message);
        }
        catch (OperationError e)
        {
            return ErrorAnswer(id, e.Category, e.Message);
        }
        catch (Exception e)
        {
            // An exception outside the library's own error types is a defect in the library.
            return Fail(id, "crash", "detail", e.GetType().Name + ": " + e.Message);
        }
    }

    private static byte[] Fail(string id, string status, string field, string text)
    {
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms))
        {
            w.WriteStartObject();
            w.WriteString("id", id);
            w.WriteString("status", status);
            w.WriteString(field, text);
            w.WriteEndObject();
        }

        return ms.ToArray();
    }

    private static byte[] ErrorAnswer(string id, string category, string message)
    {
        using var ms = new MemoryStream();
        using (var w = new Utf8JsonWriter(ms))
        {
            w.WriteStartObject();
            w.WriteString("id", id);
            w.WriteString("status", "error");
            w.WriteStartObject("error");
            w.WriteString("category", category);
            w.WriteString("message", message);
            w.WriteEndObject();
            w.WriteEndObject();
        }

        return ms.ToArray();
    }
}
