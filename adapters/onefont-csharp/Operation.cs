using System;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;

namespace OneFontKit.Adapter;

/// <summary>
/// One kit operation. A class per operation in its own file; the host finds them by reflection, so
/// adding an operation never touches shared code.
/// </summary>
internal interface IOperation
{
    /// <summary>The operation name in the run request (docs/ops-*.md).</summary>
    string Name { get; }

    /// <summary>
    /// Runs the operation and writes the answer's fields (everything but the request id) into the open
    /// JSON object. Writes <c>status</c> first.
    /// </summary>
    void Run(Request request, Utf8JsonWriter answer);

    /// <summary>Capabilities beyond the operation name that this operation provides.</summary>
    IEnumerable<string> Capabilities => [];
}

/// <summary>A font the request names: its corpus path, face index and the file's bytes.</summary>
internal sealed record RequestFont(string Path, int Face, byte[] Data);

/// <summary>One <c>run</c> request, as docs/adapter-protocol.md describes it. There is no expectation in it.</summary>
internal sealed class Request(JsonElement message)
{
    public JsonElement Args => message.GetProperty("args");

    /// <summary>The binary input, empty when the operation takes none.</summary>
    public byte[] Input => message.TryGetProperty("input", out JsonElement v) && v.GetString() is { Length: > 0 } s
        ? Convert.FromBase64String(s) : [];

    /// <summary>
    /// The case text as code points: from <c>codepoints</c> as given (which may hold lone surrogates), or
    /// from <c>text</c>, which is valid Unicode. Positions in every answer count these.
    /// </summary>
    public int[] CodePoints()
    {
        if (message.TryGetProperty("codepoints", out JsonElement cps))
        {
            var list = new List<int>(cps.GetArrayLength());
            foreach (JsonElement c in cps.EnumerateArray())
            {
                list.Add(c.GetInt32());
            }

            return [.. list];
        }

        string text = message.GetProperty("text").GetString()!;
        var result = new List<int>(text.Length);
        foreach (Rune r in text.EnumerateRunes())
        {
            result.Add(r.Value);
        }

        return [.. result];
    }

    public List<RequestFont> Fonts()
    {
        var list = new List<RequestFont>();
        if (message.TryGetProperty("fonts", out JsonElement fonts))
        {
            foreach (JsonElement f in fonts.EnumerateArray())
            {
                list.Add(new RequestFont(f.GetProperty("path").GetString()!, f.GetProperty("face").GetInt32(),
                    Convert.FromBase64String(f.GetProperty("base64").GetString()!)));
            }
        }

        return list;
    }
}

/// <summary>The library refused the input for a stated reason (a limit, an invalid envelope).</summary>
internal sealed class OperationError(string category, string message) : Exception(message)
{
    public string Category { get; } = category;
}

/// <summary>The adapter cannot answer this case (reported as <c>unsupported</c>).</summary>
internal sealed class UnsupportedCase(string reason) : Exception(reason);
