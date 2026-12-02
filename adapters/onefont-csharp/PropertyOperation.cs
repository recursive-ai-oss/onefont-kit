using System;
using System.Collections.Generic;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>property</c> (docs/ops-property.md): one Unicode property for each code point of the text, from the library's
/// <see cref="UnicodeProperties"/> and <see cref="TextSegmentation"/> calls.
/// </summary>
internal sealed class PropertyOperation : IOperation
{
    public string Name => "property";

    public void Run(Request request, Utf8JsonWriter answer)
    {
        int[] cps = request.CodePoints();
        string kind = request.Args.GetProperty("kind").GetString() ?? "";
        Func<int, Action<Utf8JsonWriter>> value = kind switch
        {
            "joining-type" => cp => w => w.WriteStringValue(JoiningLetter(UnicodeProperties.GetJoiningKind(cp))),
            "east-asian-wide" => cp => w => w.WriteBooleanValue(TextSegmentation.IsEastAsianWide(cp)),
            "syllable-script" => cp => w => w.WriteBooleanValue(UnicodeProperties.IsSyllableScript(cp)),
            _ => throw new UnsupportedCase($"property {kind}"),
        };

        answer.WriteString("status", "ok");
        answer.WriteStartArray("values");
        foreach (int cp in cps)
        {
            value(cp)(answer);
        }

        answer.WriteEndArray();
    }

    /// <summary>The Unicode short name of a Joining_Type value.</summary>
    private static string JoiningLetter(JoiningKind kind) => kind switch
    {
        JoiningKind.None => "U",
        JoiningKind.Left => "L",
        JoiningKind.Right => "R",
        JoiningKind.Dual => "D",
        JoiningKind.Causing => "C",
        JoiningKind.Transparent => "T",
        _ => throw new OperationError("other", $"unknown joining kind {kind}"),
    };
}
