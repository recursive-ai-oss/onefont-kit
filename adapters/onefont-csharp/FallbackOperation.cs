using System;
using System.Collections.Generic;
using System.Text;
using System.Text.Json;
using OneFont;

namespace OneFontKit.Adapter;

/// <summary>
/// <c>fallback</c> (docs/ops-fallback.md): the runs of one font that <see cref="FontFallbackChain"/> assigns.
/// The text is shaped through the chain and the clusters are merged by face; the chain's UTF-16 cluster
/// offsets are converted to code point indices.
/// </summary>
internal sealed class FallbackOperation : IOperation
{
    public string Name => "fallback";

    public void Run(Request request, Utf8JsonWriter answer)
    {
        int[] cps = request.CodePoints();
        var faces = new List<FontFace>();
        foreach (RequestFont font in request.Fonts())
        {
            try
            {
                faces.Add(FontFace.Load(font.Data, font.Face));
            }
            catch (FontFormatException e)
            {
                throw new OperationError("invalid-font", e.Message);
            }
        }

        if (faces.Count == 0)
        {
            throw new UnsupportedCase("no fonts");
        }

        var text = new StringBuilder(cps.Length * 2);
        var unitToIndex = new List<int>(cps.Length * 2 + 1);
        for (int i = 0; i < cps.Length; i++)
        {
            unitToIndex.Add(i);
            if (cps[i] >= 0x10000)
            {
                text.Append(char.ConvertFromUtf32(cps[i]));
                unitToIndex.Add(-1);
            }
            else if (cps[i] is >= 0xD800 and <= 0xDFFF)
            {
                throw new UnsupportedCase("a lone surrogate (the library shapes it as U+FFFD)");
            }
            else
            {
                text.Append((char)cps[i]);
            }
        }

        unitToIndex.Add(cps.Length);

        var runs = new List<(int Start, int End, int Face)>();
        if (cps.Length > 0)
        {
            FontFallbackChain chain;
            try
            {
                chain = new FontFallbackChain(faces);
            }
            catch (ArgumentException e)
            {
                // A chain holds at most FontFallbackChain.MaxFaces faces.
                throw new OperationError("limit", e.Message);
            }

            var shaped = new ShapedRun();
            try
            {
                chain.ShapeRun(text.ToString(), shaped);
            }
            catch (FontFormatException e)
            {
                throw new OperationError("invalid-font", e.Message);
            }
            catch (ArgumentException e)
            {
                throw new OperationError("limit", e.Message);
            }
            foreach (ShapedClusterRange cluster in shaped.Clusters)
            {
                int start = Index(unitToIndex, cluster.Start);
                int end = Index(unitToIndex, cluster.Start + cluster.Length);
                if (runs.Count > 0 && runs[^1].Face == cluster.FaceIndex)
                {
                    runs[^1] = (runs[^1].Start, end, cluster.FaceIndex);
                }
                else
                {
                    runs.Add((start, end, cluster.FaceIndex));
                }
            }
        }

        answer.WriteString("status", "ok");
        answer.WriteStartArray("runs");
        foreach ((int start, int end, int face) in runs)
        {
            answer.WriteStartArray();
            answer.WriteNumberValue(start);
            answer.WriteNumberValue(end);
            answer.WriteNumberValue(face);
            answer.WriteEndArray();
        }

        answer.WriteEndArray();
    }

    private static int Index(List<int> unitToIndex, int unit)
    {
        int index = unitToIndex[unit];
        if (index < 0)
        {
            throw new OperationError("other", $"a cluster boundary falls inside a surrogate pair at UTF-16 offset {unit}");
        }

        return index;
    }
}
