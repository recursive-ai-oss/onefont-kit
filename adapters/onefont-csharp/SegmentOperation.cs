using System;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>segment</c> (docs/ops-segment.md): break positions of the text for one kind. The library counts in
/// UTF-16 offsets; every offset it returns is converted to a code point index.
/// </summary>
internal sealed class SegmentOperation : IOperation
{
    public string Name => "segment";

    public void Run(Request request, Utf8JsonWriter answer)
    {
        int[] cps = request.CodePoints();
        var text = new StringBuilder(cps.Length * 2);
        // unitToIndex[u] is the code point index of UTF-16 offset u, or -1 inside a surrogate pair.
        var unitToIndex = new List<int>(cps.Length * 2 + 1);
        for (int i = 0; i < cps.Length; i++)
        {
            int cp = cps[i];
            unitToIndex.Add(i);
            if (cp >= 0x10000)
            {
                text.Append(char.ConvertFromUtf32(cp));
                unitToIndex.Add(-1);
            }
            else
            {
                text.Append((char)cp);
            }
        }

        unitToIndex.Add(cps.Length);
        string s = text.ToString();

        string kind = request.Args.GetProperty("kind").GetString() ?? "";
        bool wantMandatory = request.Args.TryGetProperty("mandatory", out JsonElement m) && m.ValueKind == JsonValueKind.True;
        var breaks = new List<int>();
        var mandatory = new List<int>();
        switch (kind)
        {
            case "line":
                {
                    LineBreakOpportunity[] opportunities = TextSegmentation.GetLineBreakOpportunities(s);
                    for (int u = 0; u < opportunities.Length; u++)
                    {
                        if (opportunities[u] == LineBreakOpportunity.None)
                        {
                            continue;
                        }

                        breaks.Add(Index(unitToIndex, u));
                        if (opportunities[u] == LineBreakOpportunity.Mandatory)
                        {
                            mandatory.Add(Index(unitToIndex, u));
                        }
                    }

                    break;
                }

            case "grapheme":
                AddAll(breaks, unitToIndex, TextSegmentation.GetGraphemeBoundaries(s));
                break;
            case "word":
                AddAll(breaks, unitToIndex, TextSegmentation.GetWordBoundaries(s));
                break;
            case "sentence":
                AddAll(breaks, unitToIndex, TextSegmentation.GetSentenceBoundaries(s));
                break;
            default:
                throw new UnsupportedCase($"segmentation kind {kind}");
        }

        answer.WriteString("status", "ok");
        Write(answer, "breaks", breaks);
        if (wantMandatory)
        {
            if (kind != "line")
            {
                throw new UnsupportedCase("mandatory breaks of a kind other than line");
            }

            Write(answer, "mandatory", mandatory);
        }
    }

    private static int Index(List<int> unitToIndex, int unit)
    {
        int index = unitToIndex[unit];
        if (index < 0)
        {
            // A boundary inside a surrogate pair is not a position the contract has.
            throw new OperationError("other", $"the library reports a boundary inside a surrogate pair at UTF-16 offset {unit}");
        }

        return index;
    }

    private static void AddAll(List<int> into, List<int> unitToIndex, int[] units)
    {
        foreach (int u in units)
        {
            into.Add(Index(unitToIndex, u));
        }
    }

    private static void Write(Utf8JsonWriter w, string name, List<int> values)
    {
        w.WriteStartArray(name);
        foreach (int v in values)
        {
            w.WriteNumberValue(v);
        }

        w.WriteEndArray();
    }
}
