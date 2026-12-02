using System;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>bidi</c> (docs/ops-bidi.md): UAX #9 over the whole text as one paragraph shown on one line.
/// Levels come from the library's code point entry points, which keep a marker for characters rule X9
/// removes; rule L1 is then applied to the line, and rule L2 gives the visual order of what is shown.
/// </summary>
internal sealed class BidiOperation : IOperation
{
    public string Name => "bidi";

    public void Run(Request request, Utf8JsonWriter answer)
    {
        int[] cps = request.CodePoints();
        TextDirection direction = request.Args.GetProperty("direction").GetString() switch
        {
            "auto" => TextDirection.Auto,
            "ltr" => TextDirection.LeftToRight,
            "rtl" => TextDirection.RightToLeft,
            string other => throw new UnsupportedCase($"paragraph direction {other}"),
            _ => throw new UnsupportedCase("no paragraph direction"),
        };

        byte[] levels = new byte[cps.Length];
        int paragraphLevel = TextShaping.ResolveBidiLevels(cps, direction, levels);
        TextShaping.ResetTrailingWhitespace(cps, levels, paragraphLevel);
        int[] order = new int[cps.Length];
        int shown = TextShaping.GetVisualOrder(levels, order);

        answer.WriteString("status", "ok");
        answer.WriteNumber("paragraph_level", paragraphLevel);
        answer.WriteStartArray("levels");
        foreach (byte level in levels)
        {
            if (level == TextShaping.BidiRemoved)
            {
                answer.WriteStringValue("x");
            }
            else
            {
                answer.WriteNumberValue(level);
            }
        }

        answer.WriteEndArray();
        answer.WriteStartArray("order");
        for (int i = 0; i < shown; i++)
        {
            answer.WriteNumberValue(order[i]);
        }

        answer.WriteEndArray();
    }
}
